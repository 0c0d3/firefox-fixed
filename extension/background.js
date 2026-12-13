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
 * Extract the O= (organization) RDN from a DN string as formatted by
 * Firefox ("CN=...,O=...,C=..."). Escaped commas are not handled: this is
 * a display heuristic, and the raw subject DN is shown too.
 */
function extractOrganization(dn) {
  if (!dn) {
    return null;
  }
  const match = /(?:^|,)\s*O=([^,]+)/.exec(dn);
  return match ? match[1].trim() : null;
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

async function onHeadersReceived(details) {
  if (details.type !== "main_frame" || !details.url.startsWith("https://")) {
    return;
  }
  if (details.tabId < 0) {
    return;
  }
  try {
    // `blocking` is required for getSecurityInfo; certificateChain: true
    // lets the popup show the chain length and the root issuer later.
    const info = await browser.webRequest.getSecurityInfo(details.requestId, {
      certificateChain: true,
    });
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

browser.webRequest.onHeadersReceived.addListener(
  onHeadersReceived,
  { urls: ["https://*/*"], types: ["main_frame"] },
  ["blocking"]
);

console.log(`${LOG_PREFIX} background ready`);
