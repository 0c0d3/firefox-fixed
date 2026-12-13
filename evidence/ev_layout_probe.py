#!/usr/bin/env python3
"""Diagnose the EV identity layout and try the candidate CSS live.

Run against the sandbox Firefox (injected omni.ja) with a throwaway profile.
It measures the current identity block on PayPal, applies candidate inline
styles in the chrome scope, measures again and saves element screenshots of
#identity-box and #urlbar (real cropped PNGs, no GIFs).
"""

import base64
import json
import socket
import sys
import time

HOST = "127.0.0.1"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 2828
OUT = sys.argv[2] if len(sys.argv) > 2 else "/tmp/opencode/firefox-ev/ev-layout"
URL = sys.argv[3] if len(sys.argv) > 3 else "https://www.paypal.com/"

MEASURE = r"""
const ids = [
  "urlbar",
  "identity-box",
  "identity-icon-box",
  "identity-icon-label",
  "identity-icon",
  "trust-icon-container",
  "trust-icon",
  "trust-label",
];
const out = { ids: {}, trustGate: null, isEV: null, labelValue: null };
out.trustGate = Services.prefs.getBoolPref(
  "browser.urlbar.trustPanel.featureGate",
  false
);
out.isEV = gIdentityHandler._isEV;
out.labelValue = document.getElementById("identity-icon-label")?.value ?? null;
for (const id of ids) {
  const el = document.getElementById(id);
  if (!el) {
    out.ids[id] = null;
    continue;
  }
  const cs = getComputedStyle(el);
  const r = el.getBoundingClientRect();
  out.ids[id] = {
    display: cs.display,
    visibility: cs.visibility,
    color: cs.color,
    background: cs.backgroundColor,
    width: Math.round(r.width),
    height: Math.round(r.height),
    x: Math.round(r.x),
    y: Math.round(r.y),
  };
}
return JSON.stringify(out);
"""

APPLY = r"""
const iconBox = document.getElementById("identity-icon-box");
const label = document.getElementById("identity-icon-label");
const trust = document.getElementById("trust-icon-container");
iconBox.style.display = "flex";
iconBox.style.alignItems = "center";
iconBox.style.backgroundColor = "#0a2540";
iconBox.style.borderRadius = "6px";
label.style.color = "#ffffff";
label.style.display = "block";
label.style.maxWidth = "26ch";
label.style.overflow = "hidden";
label.style.textOverflow = "ellipsis";
label.style.whiteSpace = "nowrap";
label.style.paddingInline = "6px 8px";
if (trust) {
  trust.style.display = "none";
}
return "applied";
"""


def connect():
    deadline = time.time() + 90
    last = None
    while time.time() < deadline:
        try:
            return socket.create_connection((HOST, PORT), timeout=40)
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


def screenshot_element(sock, msg_id, element_id, path):
    resp = send(
        sock,
        msg_id,
        "WebDriver:TakeScreenshot",
        {"id": element_id, "hash": False, "full": False},
    )
    if resp[2]:
        print(f"screenshot {path}: ERROR {resp[2]}")
        return False
    data = result(resp)
    with open(path, "wb") as handle:
        handle.write(base64.b64decode(data))
    print(f"screenshot saved: {path}")
    return True


sock = connect()
print("greeting:", read_message(sock))
print("newSession:", send(sock, 1, "WebDriver:NewSession", {"capabilities": {}}))
send(sock, 2, "Marionette:SetContext", {"value": "content"})
print("navigate:", send(sock, 3, "WebDriver:Navigate", {"url": URL}))
time.sleep(2)
send(sock, 4, "Marionette:SetContext", {"value": "chrome"})

before = result(
    send(sock, 5, "WebDriver:ExecuteScript", {"script": MEASURE, "args": []})
)
print("BEFORE:", before)

# Element reference for #identity-box, then a cropped screenshot.
elem = result(
    send(
        sock,
        6,
        "WebDriver:ExecuteScript",
        {"script": 'return document.getElementById("identity-box");', "args": []},
    )
)
eid = None
if isinstance(elem, dict):
    eid = elem.get("element-6066-11e4-a52e-4f735466cecf")
if eid:
    screenshot_element(sock, 7, eid, OUT + "-before-identity.png")

print(
    "apply:",
    result(
        send(
            sock,
            8,
            "WebDriver:ExecuteScript",
            {"script": APPLY, "args": []},
        )
    ),
)

after = result(
    send(sock, 9, "WebDriver:ExecuteScript", {"script": MEASURE, "args": []})
)
print("AFTER:", after)

elem = result(
    send(
        sock,
        10,
        "WebDriver:ExecuteScript",
        {"script": 'return document.getElementById("identity-box");', "args": []},
    )
)
eid = elem.get("element-6066-11e4-a52e-4f735466cecf") if isinstance(elem, dict) else None
if eid:
    screenshot_element(sock, 11, eid, OUT + "-after-identity.png")

elem = result(
    send(
        sock,
        12,
        "WebDriver:ExecuteScript",
        {"script": 'return document.getElementById("urlbar");', "args": []},
    )
)
eid = elem.get("element-6066-11e4-a52e-4f735466cecf") if isinstance(elem, dict) else None
if eid:
    screenshot_element(sock, 13, eid, OUT + "-after-urlbar.png")

sock.close()
