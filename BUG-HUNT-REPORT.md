# Bug hunt report - firefox-ev-signer (extension/)

Date: 2026-12-15
Scope: `extension/background.js`, `extension/popup.js` (plus manifest/css/html
review). The Firefox patch under `patches/` was not re-applied (no mozilla-central
build in this environment); the extension is the runnable part of this repo.

## Bugs found and fixed

### BH-01 - Organization extracted from DN was wrong for quoted/escaped values
- File: `extension/background.js` (`extractOrganization`)
- Description: the old regex `/(?:^|,)\s*O=([^,]+)/` stops at the first comma,
  even inside a quoted or escaped value. Real DNs from this repo's own evidence:
  `O="PayPal, Inc."` -> returned `"PayPal`; `O=DigiCert\, Inc.` -> returned
  `DigiCert\`. This is the EV signer name, the most important field in the panel.
- Impact: wrong signer institution displayed (the exact thing the UI is for).
- Fix: split the DN honoring quotes and backslash escapes, then unquote and
  unescape the O= value (RFC 4514, including `\xx` hex escapes).
- Verification: `tests/background.test.js` - PayPal quoted comma, escaped
  comma, hex escape, plain value, missing/empty O=.

### BH-02 - Popup could show another site's certificate (stale tab record)
- File: `extension/popup.js` (`main`, new `sameOrigin`)
- Description: the background script only sees HTTPS responses, so a tab that
  later navigates to an HTTP/about page keeps the previous HTTPS record, and
  the popup rendered it as "Certificado TLS de la pestaña activa".
- Impact: misleading identity display (a security UI showing the wrong site).
- Fix: only render when the record's origin matches the active tab's current
  URL; otherwise show the empty state. Fails closed when `tab.url` is not
  visible to the extension.
- Verification: code path exercised manually (popup harness is evidence-only);
  logic covered by review, no DOM test framework in the repo.

### BH-03 - Out-of-order async responses could overwrite a newer navigation
- File: `extension/background.js` (`onHeadersReceived`, `latestSeqByTab`)
- Description: `getSecurityInfo` is awaited, so two overlapping main-frame
  responses for the same tab can resolve out of order and the older one wins
  the `storage.session.set`.
- Impact: popup shows the previous page's certificate after a fast navigation
  or redirect chain.
- Fix: monotonic per-request sequence; only the latest sequence for a tab is
  allowed to write. Tab close invalidates in-flight responses.
- Verification: `tests/background.test.js` ("newest navigation wins").

### BH-04 - Records of closed tabs kept for the whole session
- File: `extension/background.js` (`forgetTab`, `tabs.onRemoved`)
- Description: `storage.session` entries keyed `tab-<id>` were never removed
  when a tab closed.
- Impact: small unbounded growth of session storage (low).
- Fix: remove the key (and the sequence entry) on `tabs.onRemoved`.
- Verification: `tests/background.test.js` ("closing a tab ...").

## Residual risks / not fixed

- `extractOrganization` assumes comma-separated RDNs; DN strings using `;` or
  multi-valued RDNs (`+`) are not handled. The raw subject DN is always shown.
- The `"tab-"` storage prefix is duplicated in `background.js` and `popup.js`;
  a shared constant would need a bundler/module setup the prototype does not have.
- Popup correctness depends on `tab.url` being visible (granted by the
  `https://*/*` host permission). On pages where it is hidden the popup shows
  "no data" rather than risking a wrong identity.
- No automated in-Firefox test: the run below is a manual headless smoke test.

## Verification

```bash
# unit tests (node 18+)
node --test tests/            # 3 tests, pass

# manifest lint (web-ext 9.4, node 22 from the sandbox tooling)
PATH=/tmp/opencode/firefox-ev/node/bin:/tmp/opencode/firefox-ev/tools/node_modules/.bin:$PATH \
  web-ext lint --source-dir extension      # errors 0, notices 0, warnings 0

# headless smoke test in the installed Firefox 162 (temporary install)
MOZ_HEADLESS=1 web-ext run --source-dir extension --firefox /usr/bin/firefox \
  --firefox-profile /tmp/opencode/ff-ev-smoke-profile --keep-profile-changes \
  --no-reload --start-url https://example.com -v
# log shows: "[ff-ev] background ready" and a captured record for
# https://example.com/ (state secure, TLSv1.3, chainLength 4,
# issuerOrganization "SSL Corporation")
```
