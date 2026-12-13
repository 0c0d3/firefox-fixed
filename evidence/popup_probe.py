#!/usr/bin/env python3
"""Headless check of the FF-EV popup rendering with fixture records.

Runs against a *sandbox* Firefox started with --marionette and a throwaway
profile. It loads the popup harness for each EV state and reads back the DOM
and the computed background color of the signer block.
"""

import base64
import json
import socket
import sys
import time

HOST = "127.0.0.1"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 2828
BASE = "file:///tmp/opencode/firefox-ev/extension-test/_harness.html"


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


SCRIPT = """
const signer = document.querySelector(".signer");
const note = document.querySelector(".ev-note");
const name = document.querySelector(".signer-name");
return JSON.stringify({
  evDataset: document.body.dataset.ev,
  signerClass: signer ? signer.className : null,
  signerBg: signer ? getComputedStyle(signer).backgroundColor : null,
  signerName: name ? name.textContent : null,
  signerLabel: document.querySelector(".signer-label")?.textContent ?? null,
  note: note ? note.textContent.trim() : null,
  badges: [...document.querySelectorAll(".badge")].map((b) => b.textContent),
  hasBlueAnywhere: [...document.querySelectorAll("*")].some(
    (n) => getComputedStyle(n).backgroundColor === "rgb(10, 37, 64)"
  ),
});
"""

sock = connect()
print("greeting:", read_message(sock))
print("newSession:", send(sock, 1, "WebDriver:NewSession", {"capabilities": {}}))
msg_id = 10
for state in ("1", "0", "unknown"):
    send(sock, msg_id, "WebDriver:Navigate", {"url": f"{BASE}?ev={state}"})
    time.sleep(1)
    resp = send(
        sock, msg_id + 1, "WebDriver:ExecuteScript", {"script": SCRIPT, "args": []}
    )
    print(f"ev={state}: {result(resp)}")
    shot = result(
        send(
            sock,
            msg_id + 2,
            "WebDriver:TakeScreenshot",
            {"hash": False, "full": False},
        )
    )
    out = f"/tmp/opencode/firefox-ev/popup-shot-ev-{state}.png"
    with open(out, "wb") as handle:
        handle.write(base64.b64decode(shot))
    print(f"ev={state}: screenshot {out}")
    msg_id += 3
sock.close()
