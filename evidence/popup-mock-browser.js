"use strict";

// Test-only mock of the small WebExtension surface used by popup.js.
// ?ev=1 -> isExtendedValidation true; ?ev=0 -> false; anything else -> null.
const params = new URLSearchParams(location.search);
const evParam = params.get("ev");
const isEV = evParam === "1" ? true : evParam === "0" ? false : null;

const record = {
  url: "https://example.com/",
  capturedAt: Date.now(),
  state: "secure",
  isExtendedValidation: isEV,
  isUntrusted: null,
  isDomainMismatch: null,
  isNotValidAtThisTime: null,
  protocolVersion: "TLSv1.3",
  cipherSuite: "TLS_AES_128_GCM_SHA256",
  errorMessage: null,
  chainLength: 4,
  certificate: {
    subject: "CN=example.com",
    issuer: "CN=Cloudflare TLS Issuing ECC CA 3,O=SSL Corporation,C=US",
    organization: isEV === true ? "Banco Ejemplo, S.A." : null,
    issuerOrganization: "SSL Corporation",
    validity: {
      start: Date.now() - 86400000,
      end: Date.now() + 86400000,
    },
    fingerprintSha256:
      "56986996436e5efd8e9355479c92c97ac3a5c1d25699783239674cb44d0c5220",
    serialNumber: "77:28:85:10:DF:7E:2B:1D:5B:1E:BC:34:9A:11:DB:61",
  },
};

window.browser = {
  tabs: {
    query: async () => [{ id: 1 }],
  },
  storage: {
    session: {
      get: async (key) => ({ [key]: record }),
    },
  },
};
