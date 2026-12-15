"use strict";

/**
 * FF-EV prototype background script.
 *
 * For every top-level HTTPS response it asks Firefox for the TLS
 * security info (webRequest.getSecurityInfo), extracts the certificate
 * fields that the WebExtension API really exposes, logs one JSON line and
 * stores the record for the popup of that tab.
 *
 * It deliberately does NOT try to decide "EV". Firefox's API exposes an
 * `isExtendedValidation` boolean, but not the certificate policy OIDs, so
 * the extension cannot verify EV on its own. It only reports what Firefox
 * computed, with that caveat visible in the UI.
 */

const LOG_PREFIX = "[ff-ev]";
const STORAGE_PREFIX = "tab-";

/**
 * Split a DN string on the commas that separate RDNs, honoring quoted
 * values (O="PayPal, Inc.") and backslash escapes (O=Acme\, Inc.).
 */
function splitDn(dn) {
  const rdns = [];
  let current = "";
  let quoted = false;
  for (let i = 0; i < dn.length; i += 1) {
    const ch = dn[i];
    if (ch === "\\" && i + 1 < dn.length) {
      current += ch + dn[i + 1];
      i += 1;
    } else if (ch === '"') {
      quoted = !quoted;
      current += ch;
    } else if (ch === "," && !quoted) {
      rdns.push(current);
      current = "";
    } else {
      current += ch;
    }
  }
  rdns.push(current);
  return rdns;
}

/** Unquote/unescape an RFC 4514 attribute value. */
function unescapeDnValue(value) {
  let v = value.trim();
  if (v.length >= 2 && v.startsWith('"') && v.endsWith('"')) {
    v = v.slice(1, -1);
  }
  return v.replace(/\\([0-9a-fA-F]{2}|.)/g, (_all, esc) =>
    esc.length === 2 && /^[0-9a-fA-F]{2}$/.test(esc)
      ? String.fromCharCode(parseInt(esc, 16))
      : esc
  );
}

/**
 * Extract the O= (organization) RDN from a DN string as formatted by
 * Firefox ("CN=...,O=...,C=..."). Handles quoted and escaped values; the
 * raw subject DN is shown too.
 */
function extractOrganization(dn) {
  if (!dn) {
    return null;
  }
  for (const rdn of splitDn(dn)) {
    const match = /^\s*O\s*=\s*([\s\S]*)$/.exec(rdn);
    if (match) {
      return unescapeDnValue(match[1]) || null;
    }
  }
  return null;
}

function toRecord(details, info) {
  const certificates = Array.isArray(info.certificates)
    ? info.certificates
    : [];
  const leaf = certificates[0] || null;
  return {
    url: details.url,
    capturedAt: Date.now(),
    state: info.state ?? "unknown",
    // Reported by Firefox, not verified by this extension.
    isExtendedValidation:
      typeof info.isExtendedValidation === "boolean"
        ? info.isExtendedValidation
        : null,
    isUntrusted: info.isUntrusted ?? null,
    isDomainMismatch: info.isDomainMismatch ?? null,
    isNotValidAtThisTime: info.isNotValidAtThisTime ?? null,
    protocolVersion: info.protocolVersion ?? null,
    cipherSuite: info.cipherSuite ?? null,
    errorMessage: info.errorMessage ?? null,
    chainLength: certificates.length,
    certificate: leaf
      ? {
          subject: leaf.subject ?? null,
          issuer: leaf.issuer ?? null,
          organization: extractOrganization(leaf.subject),
          issuerOrganization: extractOrganization(leaf.issuer),
          validity: leaf.validity ?? null,
          fingerprintSha256: leaf.fingerprint?.sha256 ?? null,
          serialNumber: leaf.serialNumber ?? null,
        }
      : null,
  };
}

// Monotonic sequence per tab: getSecurityInfo is async, so an older response
// could otherwise overwrite the record of a newer navigation (redirects,
// fast navigation). A navigation start also invalidates in-flight requests.
let requestSeq = 0;
const latestSeqByTab = new Map();

async function onHeadersReceived(details) {
  if (details.type !== "main_frame" || !details.url.startsWith("https://")) {
    return;
  }
  if (details.tabId < 0) {
    return;
  }
  const mySeq = (requestSeq += 1);
  latestSeqByTab.set(details.tabId, mySeq);
  try {
    // `blocking` is required for getSecurityInfo; certificateChain: true
    // lets the popup show the chain length and the root issuer later.
    const info = await browser.webRequest.getSecurityInfo(details.requestId, {
      certificateChain: true,
    });
    if (latestSeqByTab.get(details.tabId) !== mySeq) {
      // A newer navigation (or tab close) superseded this response.
      return;
    }
    const record = toRecord(details, info);
    console.log(`${LOG_PREFIX} ${JSON.stringify(record)}`);
    await browser.storage.session.set({
      [STORAGE_PREFIX + details.tabId]: record,
    });
  } catch (error) {
    console.error(
      `${LOG_PREFIX} getSecurityInfo failed for ${details.url}: ${error}`
    );
  }
}

function forgetTab(tabId) {
  latestSeqByTab.delete(tabId);
  return browser.storage.session
    .remove(STORAGE_PREFIX + tabId)
    .catch((error) => console.error(`${LOG_PREFIX} forget tab ${tabId}: ${error}`));
}

// Do not keep records of closed tabs for the rest of the session.
browser.tabs.onRemoved.addListener((tabId) => {
  forgetTab(tabId);
});

browser.webRequest.onHeadersReceived.addListener(
  onHeadersReceived,
  { urls: ["https://*/*"], types: ["main_frame"] },
  ["blocking"]
);

console.log(`${LOG_PREFIX} background ready`);
