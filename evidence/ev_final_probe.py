#!/usr/bin/env python3
"""Final check of the EV signer chip after injecting the packaged patch.

Measures the identity block on a real EV site and on a normal site, then saves
element screenshots of #identity-box and #urlbar (real cropped PNGs).
"""

import base64
import json
import socket
import sys
import time

HOST = "127.0.0.1"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 2828
OUT = sys.argv[2] if len(sys.argv) > 2 else "/tmp/opencode/firefox-ev/ev-final"

SITES = [
    ("ev-paypal", "https://www.paypal.com/"),
    ("normal-example", "https://example.com/"),
]

MEASURE = r"""
const ids = [
  "urlbar",
  "identity-box",
  "identity-icon-box",
  "identity-icon-label",
  "identity-icon",
  "trust-icon-container",
  "trust-icon",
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


def element_id(sock, msg_id, dom_id):
    elem = result(
        send(
            sock,
            msg_id,
            "WebDriver:ExecuteScript",
            {"script": f'return document.getElementById("{dom_id}");', "args": []},
        )
    )
    if isinstance(elem, dict):
        return elem.get("element-6066-11e4-a52e-4f735466cecf")
    return None


def shot(sock, msg_id, dom_id, path):
    eid = element_id(sock, msg_id, dom_id)
    if not eid:
        print(f"screenshot {path}: no element id")
        return
    resp = send(
        sock,
        msg_id + 1,
        "WebDriver:TakeScreenshot",
        {"id": eid, "hash": False, "full": False},
    )
    if resp[2]:
        print(f"screenshot {path}: ERROR {resp[2]}")
        return
    with open(path, "wb") as handle:
        handle.write(base64.b64decode(result(resp)))
    print(f"screenshot saved: {path}")


sock = connect()
print("greeting:", read_message(sock))
print("newSession:", send(sock, 1, "WebDriver:NewSession", {"capabilities": {}}))
send(sock, 2, "WebDriver:SetTimeouts", {"pageLoad": 20000, "script": 30000})

msg_id = 10
for slug, url in SITES:
    try:
        send(sock, msg_id, "Marionette:SetContext", {"value": "content"})
        nav = send(sock, msg_id + 1, "WebDriver:Navigate", {"url": url})
        time.sleep(1)
        send(sock, msg_id + 2, "Marionette:SetContext", {"value": "chrome"})
        state = result(
            send(
                sock,
                msg_id + 3,
                "WebDriver:ExecuteScript",
                {"script": MEASURE, "args": []},
            )
        )
        print(f"site {slug}: nav_error={nav[2]} state={state}")
        shot(sock, msg_id + 4, "identity-box", f"{OUT}-{slug}-identity.png")
        shot(sock, msg_id + 6, "urlbar", f"{OUT}-{slug}-urlbar.png")
    except Exception as exc:
        print(f"site {slug}: FAILED {exc!r}")
    msg_id += 10
sock.close()
