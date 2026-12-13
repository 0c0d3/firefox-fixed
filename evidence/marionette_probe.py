#!/usr/bin/env python3
"""Minimal Marionette client to inspect the patched Firefox chrome UI.

Talks to a *sandbox* Firefox launched with --marionette and a throwaway
profile. It never touches the user's Firefox. No external dependencies.
"""

import base64
import json
import socket
import sys
import time

HOST = "127.0.0.1"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 2828
SHOT = sys.argv[2] if len(sys.argv) > 2 else "/tmp/opencode/firefox-ev/chrome-shot.png"
URL = sys.argv[3] if len(sys.argv) > 3 else "https://example.com"


def connect():
    deadline = time.time() + 90
    last = None
    while time.time() < deadline:
        try:
            return socket.create_connection((HOST, PORT), timeout=10)
        except OSError as exc:  # Firefox still starting
            last = exc
            time.sleep(0.5)
    raise SystemExit(f"Marionette not reachable on {HOST}:{PORT}: {last}")


def read_message(sock):
    buf = b""
    while b":" not in buf:
        chunk = sock.recv(65536)
        if not chunk:
            raise EOFError("Marionette closed the connection")
        buf += chunk
    raw_len, rest = buf.split(b":", 1)
    length = int(raw_len)
    while len(rest) < length:
        chunk = sock.recv(65536)
        if not chunk:
            raise EOFError("Marionette closed mid-message")
        rest += chunk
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
print("navigate:", send(sock, 2, "WebDriver:Navigate", {"url": URL}))
time.sleep(3)
print("setContext:", send(sock, 3, "Marionette:SetContext", {"value": "chrome"}))

script = """
const box = document.getElementById("identity-box");
const label = document.getElementById("identity-icon-label");
return JSON.stringify({
  className: box ? box.className : null,
  labelValue: label ? label.value : null,
  labelCollapsed: label ? label.collapsed : null,
  labelTooltip: label ? label.getAttribute("tooltiptext") : null,
  url: gBrowser.selectedBrowser.currentURI
    ? gBrowser.selectedBrowser.currentURI.spec
    : null,
});
"""
ui = result(send(sock, 4, "WebDriver:ExecuteScript", {"script": script, "args": []}))
print("ui:", ui)

try:
    shot = result(
        send(sock, 5, "WebDriver:TakeScreenshot", {"hash": False, "full": False})
    )
    with open(SHOT, "wb") as out:
        out.write(base64.b64decode(shot))
    print(f"screenshot saved: {SHOT} ({len(shot)} base64 chars)")
except Exception as exc:  # keep the UI evidence even if capture fails
    print("screenshot failed:", repr(exc))

sock.close()
