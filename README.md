# firefox-fixed

> Restoring the EV identity indicator so you can tell an institution from any other website in an encrypted web.

## Thesis: the web is encrypted now - identity is the missing signal

HTTPS is universal. The padlock no longer distinguishes a bank from a phishing page: both are "encrypted". Extended Validation (EV) certificates are the only widely deployed signal that binds a TLS session to a vetted legal institution, and Firefox removed the EV identity display from its UI in 2022.

This project re-implements that display in **dark blue (`#0a2540`)**, showing the **signing institution** next to the site identity. The goal is not decoration: it is to make it *observable* who is on the other side, not just that the channel is encrypted. That is the problem and the solution this repository documents.

## What is in this repo

| Path | What it is |
|---|---|
| `patches/firefox-164-ev-identity.patch` | Patch against mozilla-central (Firefox `164.0a1`): an `_isEV` branch in `browser-siteIdentity.js` plus the `identity-block.css` rule for `#0a2540`. Applies with `patch -p1`. |
| `extension/` | MV3 WebExtension prototype. Reads `webRequest` `securityInfo` and shows subject, issuer, validity and fingerprint. The signer block is painted `#0a2540` **only** when Firefox reports `isExtendedValidation === true`; otherwise it is neutral gray. |
| `docs/FORK-PLAN.md` | Full design: real mozilla-central code areas, EV policy OIDs, subject organization, colors and contrast, build requirements, and the protocols section. |
| `evidence/` | Real logs, Marionette probes, screenshots (PNG) and `SHA256SUMS`. |

## Screenshots (all real, from the sandbox)

- `evidence/ev-final-paypal-urlbar.png` - address bar on PayPal (EV): blue `#0a2540` lock + **"PayPal, Inc."** (element capture, 876x32).
- `evidence/ev-final-paypal-identity.png` - EV signer chip close-up (130x24).
- `evidence/ev-final-normal-urlbar.png` - example.com (no EV): no blue, no label.
- `evidence/popup-ev-true.png` / `popup-ev-false.png` / `popup-ev-unknown.png` - extension popup in each state.
- `evidence/fork-lite-chrome.png` - fork-lite chrome screenshot (Firefox 162 sandbox).

Note: `evidence/ev-source-paypal.png` is an earlier full-window capture that did **not**
show the chip. With `browser.urlbar.trustPanel.featureGate=true` (default in 162),
`#identity-icon-box` is `display:none`, so the computed blue was never painted. The
final patch forces it visible **only** for EV; see `docs/FORK-PLAN.md` §11.4.

## Verified results

| Test | Result |
|---|---|
| PayPal (EV) | `_isEV` truthy, class `verifiedDomain ffEvSigner`, label "PayPal, Inc.", background `rgb(10, 37, 64)` = `#0a2540` |
| example.com (no EV) | `_isEV` 0, class `verifiedDomain`, no label, transparent background |
| Other EV sites observed | Bank of America, Chase, Wells Fargo, DigiCert - same dark blue, `errors: []` |
| EV layout, packaged patch | `#identity-icon-box` `display:flex`, 128x24, `rgb(10,37,64)`; label `display:block`, 104x23, white; trust icon hidden; 2437 blue px in the cropped PNG |
| No-EV layout | `#identity-icon-box` `display:none`, 0x0; trust icon 24x24; label collapsed; **0 blue px** |
| Extension popup | `ev=1` -> `rgb(10,37,64)`; `ev=false/unknown` -> `rgb(51,56,63)`, no blue anywhere |

## Protocols: DoH, ODoH, QUIC/H3 and DoQ

| Protocol | Status | Detail |
|---|---|---|
| **DoH** (DNS over HTTPS) | Supported and verified | Native `network.trr.*`. Enabled with `mode=3` and a Cloudflare URI; Marionette confirmed `currentTrrMode=3` and pages load. |
| **ODoH** (Oblivious DoH) | Not enabled - relay side, not Firefox | Firefox ships the Oblivious HTTP code (`network.trr.use_ohttp`, `network.trr.ohttp.*`). The missing piece is a working public relay: the DNSCrypt registry lists only three (`odoh-relay.numa.rs`, `odoh-relay.edgecompute.app`, `odoh-relay.sh2o.link`) and all three answered `HTTP/1.1 204` from Fastly/Varnish instead of a valid `message/ohttp-res` in our tests. This is a limitation of today's public relays, not of Firefox and not of missing code. |
| **QUIC / HTTP3** | Pref only, not verified | `network.http.http3.enable` exists and is set, but a real run logged `Alt Svc unknown protocol h3, ignoring`, so H3 negotiation was not confirmed. |
| **DoQ** (DNS over QUIC) | Not implemented by Firefox | Firefox has no DoQ support. AdGuard runs a DoQ endpoint, but adding DoQ to Firefox needs a compiled build and a QUIC stack; in this environment the build is blocked (see below). |

## Honest limitations

- **No compiled fork.** This environment has no clang, Rust, `mach` bootstrap or the disk headroom a Firefox build needs. The patch is verified by injecting the patched resources into the `omni.ja` of a Firefox 162 sandbox and observing the real UI with Marionette - not by compiling a binary.
- **Mozilla VPN is proprietary** to Mozilla Corporation and is not modified by this project.
- **The extension cannot verify EV by itself**: Firefox's extension API exposes the `isExtendedValidation` boolean but not the certificate policy OIDs.

## Reproduce

```bash
# Extension (temporary install, separate profile, your Firefox untouched)
web-ext run --source-dir extension --firefox /tmp/opencode/firefox-ev/firefox-162/firefox/firefox

# Applied patch overview
cd <mozilla-central checkout>
patch -p1 < .../patches/firefox-164-ev-identity.patch
git diff -- browser/base/content/browser-siteIdentity.js browser/themes/shared/identity-block/identity-block.css
```

A full build, if you have the Mozilla toolchain:

```bash
./mach bootstrap
./mach build
./mach run
```

## Evidence integrity

`evidence/SHA256SUMS` lists every delivered file. Everything presented as run was run; nothing here is a mock or a screenshot of another system.
