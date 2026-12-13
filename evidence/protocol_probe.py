#!/usr/bin/env python3
"""Verify the fork-lite protocol prefs in the sandbox Firefox.

Reads the effective and default pref values in the chrome context and then
loads two HTTPS sites to check that DoH-only resolution works. Runs against a
throwaway profile; it never touches the user's Firefox.
"""

import json
import socket
import sys
import time

HOST = "127.0.0.1"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 2828

PREFS_SCRIPT = """
const p = Services.prefs;
const d = p.getDefaultBranch("");
const read = (name, fn) => {
  try {
    return fn(name);
  } catch (e) {
    return "ERR " + e;
  }
};
return JSON.stringify({
  mode: read("network.trr.mode", (n) => p.getIntPref(n)),
  modeDefault: read("network.trr.mode", (n) => d.getIntPref(n)),
  modeUserValue: p.prefHasUserValue("network.trr.mode"),
  uri: read("network.trr.uri", (n) => p.getStringPref(n)),
  uriDefault: read("network.trr.uri", (n) => d.getStringPref(n)),
  useOhttp: read("network.trr.use_ohttp", (n) => p.getBoolPref(n)),
  ohttpConfigUri: read("network.trr.ohttp.config_uri", (n) => p.getStringPref(n)),
  ohttpRelayUri: read("network.trr.ohttp.relay_uri", (n) => p.getStringPref(n)),
  ohttpUri: read("network.trr.ohttp.uri", (n) => p.getStringPref(n)),
  http3: read("network.http.http3.enable", (n) => p.getBoolPref(n)),
  http3Default: read("network.http.http3.enable", (n) => d.getBoolPref(n)),
});
"""

PAGE_SCRIPT = """
return JSON.stringify({
  title: document.title,
  url: location.href,
  readyState: document.readyState,
  text: document.body ? document.body.innerText.slice(0, 80) : null,
});
"""


def connect():
    deadline = time.time() + 90
    last = None
    while time.time() < deadline:
        try:
            return socket.create_connection((HOST, PORT), timeout=10)
        except OSError as exc:
            last = exc
            time.sleep(0.5)
    raise SystemExit(f"Marionette not reachable: {last}")


def read_message(sock):
    buf = b""
    while b":" not in buf:
        chunk = sock.recv(65536)
        if not chunk:
            raise EOFError("closed")
        buf += chunk
    raw_len, rest = buf.split(b":", 1)
    length = int(raw_len)
    while len(rest) < length:
        rest += sock.recv(65536)
    return json.loads(rest[:length].decode("utf-8"))


def send(sock, msg_id, command, params):
    payload = json.dumps([0, msg_id, command, params]).encode("utf-8")
    sock.sendall(str(len(payload)).encode("ascii") + b":" + payload)
    while True:
        response = read_message(sock)
        if response[1] == msg_id:
            return response


def result(response):
    value = response[3]
    if isinstance(value, dict) and "value" in value:
        return value["value"]
    return value


sock = connect()
print("greeting:", read_message(sock))
print("newSession:", send(sock, 1, "WebDriver:NewSession", {"capabilities": {}}))
print("chrome:", send(sock, 2, "Marionette:SetContext", {"value": "chrome"}))
prefs = result(
    send(sock, 3, "WebDriver:ExecuteScript", {"script": PREFS_SCRIPT, "args": []})
)
print("prefs:", prefs)
print("content:", send(sock, 4, "Marionette:SetContext", {"value": "content"}))
msg_id = 10
for url in ("https://example.com/", "https://mozilla.org/"):
    try:
        nav = send(sock, msg_id, "WebDriver:Navigate", {"url": url})
        time.sleep(1)
        page = result(
            send(
                sock,
                msg_id + 1,
                "WebDriver:ExecuteScript",
                {"script": PAGE_SCRIPT, "args": []},
            )
        )
        print(f"nav {url}: {nav[2]} page={page}")
    except Exception as exc:  # timeouts must not abort the remaining checks
        print(f"nav {url}: FAILED {exc!r}")
    msg_id += 2
sock.close()
