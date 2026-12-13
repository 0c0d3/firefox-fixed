#!/usr/bin/env python3
# Structural review of the DoQ draft (no compiler available for Firefox code).
# Checks: bracket balance, declared-vs-defined methods, C++/Rust FFI agreement,
# include guards, whitespace hygiene and line length. Read-only.
import re
import sys

TREE = "/tmp/opencode/firefox-doq/b"
NEW = [
    "netwerk/dns/DoQFraming.h",
    "netwerk/dns/DoQFraming.cpp",
    "netwerk/dns/DoQTransaction.h",
    "netwerk/dns/DoQTransaction.cpp",
    "netwerk/socket/neqo_glue/NeqoDoQConn.h",
    "netwerk/socket/neqo_glue/src/doq.rs",
    "netwerk/test/gtest/TestDoQFraming.cpp",
]

failures = []


def fail(msg):
    failures.append(msg)
    print(f"FAIL {msg}")


def strip_code(text):
    """Remove comments and string/char literals, keep newlines."""
    out = []
    i, n = 0, len(text)
    while i < n:
        if text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
        elif text[i] == '"':
            i += 1
            while i < n and text[i] != '"':
                i += 2 if text[i] == "\\" else 1
            i += 1
        elif text[i] == "'":
            i += 1
            while i < n and text[i] != "'":
                i += 2 if text[i] == "\\" else 1
            i += 1
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def check_balance(path):
    code = strip_code(open(path, encoding="utf-8").read())
    for open_c, close_c in (("{", "}"), ("(", ")"), ("[", "]")):
        if code.count(open_c) != code.count(close_c):
            fail(f"{path}: unbalanced {open_c}{close_c} "
                 f"({code.count(open_c)} vs {code.count(close_c)})")
    depth = 0
    for ch in code:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                fail(f"{path}: negative brace depth")
                break
    if depth != 0:
        fail(f"{path}: final brace depth {depth}")


def check_guard(path):
    text = open(path, encoding="utf-8").read()
    if path.endswith(".h"):
        match = re.search(r"#ifndef (\w+)", text)
        if not match or f"#define {match.group(1)}" not in text:
            fail(f"{path}: missing include guard")


def check_whitespace(path):
    limit = 100 if path.endswith(".rs") else 80
    for lineno, line in enumerate(open(path, encoding="utf-8"), 1):
        if line.rstrip("\n") != line.rstrip():
            fail(f"{path}:{lineno}: trailing whitespace")
        if "\t" in line:
            fail(f"{path}:{lineno}: tab character")
        if len(line.rstrip("\n")) > limit and not line.lstrip().startswith("//"):
            fail(f"{path}:{lineno}: {len(line.rstrip())} columns (limit {limit})")


def check_methods():
    header = strip_code(
        open(f"{TREE}/netwerk/dns/DoQTransaction.h", encoding="utf-8").read())
    source = open(f"{TREE}/netwerk/dns/DoQTransaction.cpp", encoding="utf-8").read()
    declared = set(re.findall(r"\b(\w+)\s*\(", header))
    for name in sorted(declared):
        if name in {"NS_DECL_THREADSAFE_ISUPPORTS", "DoQTransaction"}:
            continue
        if not re.search(rf"\b{name}\s*\(", source):
            fail(f"DoQTransaction: {name} declared in header but not defined")


def check_ffi():
    cpp = open(f"{TREE}/netwerk/socket/neqo_glue/NeqoDoQConn.h", encoding="utf-8").read()
    rust = open(f"{TREE}/netwerk/socket/neqo_glue/src/doq.rs", encoding="utf-8").read()
    c_calls = set(re.findall(r"\b(neqo_doqconn_\w+)\s*\(", cpp))
    r_defs = set(re.findall(r"fn (neqo_doqconn_\w+)\s*\(", rust))
    # addref/release are called from the RefPtr/RefCounted machinery.
    r_defs -= {"neqo_doqconn_addref", "neqo_doqconn_release"}
    if c_calls != r_defs:
        fail(f"FFI mismatch: C++ calls {sorted(c_calls - r_defs)} missing, "
             f"Rust defines {sorted(r_defs - c_calls)} unused")
    else:
        print(f"ok   FFI: {len(c_calls)} neqo_doqconn_* functions match")


def check_no_mangle():
    rust = open(f"{TREE}/netwerk/socket/neqo_glue/src/doq.rs", encoding="utf-8").read()
    fns = re.findall(r"fn (neqo_doqconn_\w+)\s*\(", rust)
    for fn in fns:
        idx = rust.find(f"fn {fn}")
        window = rust[max(0, idx - 400):idx]
        if "#[no_mangle]" not in window:
            fail(f"doq.rs: {fn} is not #[no_mangle]")


for rel in NEW:
    path = f"{TREE}/{rel}"
    check_balance(path)
    check_guard(path)
    check_whitespace(path)
    print(f"ok   structure: {rel}")

check_methods()
check_ffi()
check_no_mangle()

print()
print(f"{len(failures)} finding(s)")
sys.exit(1 if failures else 0)
