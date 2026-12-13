#!/usr/bin/env python3
"""Check the Firefox 164 source patch injected into the sandbox Firefox 162.

Records the EV signals, the identity-box state and the computed colors for one
real EV site and one normal site, and saves a real chrome screenshot for each.
Runs against a throwaway profile; it never touches the user's Firefox.
"""

import base64
import json
import socket
import sys
import time

HOST = "127.0.0.1"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 2828
SHOT_BASE = (
    sys.argv[2] if len(sys.argv) > 2 else "/tmp/opencode/firefox-ev/ev-source-shot"
)

SITES = [
    ("ev-paypal", "https://www.paypal.com/"),
    ("normal-example", "https://example.com/"),
]

READ_SCRIPT = r"""
const safe = (fn, fallback = null) => {
  try {
    return fn();
  } catch (e) {
    return "ERR " + e;
  }
};
const box = document.getElementById("identity-box");
const label = document.getElementById("identity-icon-label");
const iconBox = document.getElementById("identity-icon-box");
const secInfo = safe(() => gIdentityHandler._secInfo);
const cert = safe(() => secInfo?.serverCert);
const iData = safe(() => gIdentityHandler.getIdentityData());
const errors = safe(
  () =>
    Services.console
      .getMessageArray()
      .filter(
        (m) =>
          m instanceof Ci.nsIScriptError &&
          /browser-siteIdentity/.test(m.sourceName || "")
      )
      .map((m) => (m.errorMessage || String(m)).slice(0, 300)),
  []
);
return JSON.stringify({
  url: safe(() => gBrowser.selectedBrowser.currentURI.spec),
  isEV: safe(() => gIdentityHandler._isEV),
  secInfoEV: safe(() =>
    secInfo ? (secInfo.isExtendedValidation ?? "undefined") : null
  ),
  className: box ? box.className : null,
  labelValue: label ? label.value : null,
  labelCollapsed: label ? label.collapsed : null,
  labelBg: label ? getComputedStyle(label).backgroundColor : null,
  iconBoxBg: iconBox ? getComputedStyle(iconBox).backgroundColor : null,
  identityBoxBg: box ? getComputedStyle(box).backgroundColor : null,
  subjectOrg: iData && iData.subjectOrg !== undefined ? iData.subjectOrg : null,
  caOrg: iData && iData.caOrg !== undefined ? iData.caOrg : null,
  subject: cert ? cert.subjectName : null,
  issuer: cert ? cert.issuerName : null,
  errors: Array.isArray(errors) ? errors.slice(-3) : errors,
});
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


sock = connect()
print("greeting:", read_message(sock))
print("newSession:", send(sock, 1, "WebDriver:NewSession", {"capabilities": {}}))
send(sock, 2, "WebDriver:SetTimeouts", {"pageLoad": 15000, "script": 30000})
print("timeouts: pageLoad=15000")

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
                {"script": READ_SCRIPT, "args": []},
            )
        )
        print(f"site {slug} {url}: nav_error={nav[2]} state={state}")
        shot = result(
            send(
                sock,
                msg_id + 4,
                "WebDriver:TakeScreenshot",
                {"hash": False, "full": False},
            )
        )
        path = f"{SHOT_BASE}-{slug}.png"
        with open(path, "wb") as handle:
            handle.write(base64.b64decode(shot))
        print(f"screenshot saved: {path}")
    except Exception as exc:  # one bad site must not abort the run
        print(f"site {slug} {url}: FAILED {exc!r}")
    msg_id += 6
sock.close()
