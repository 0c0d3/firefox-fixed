"use strict";

// Zero-dependency tests for extension/background.js, run with:
//   node --test tests/
// background.js is a classic script, so it is loaded in a vm context with a
// minimal `browser` mock.

const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

function deferred() {
  let resolve;
  const promise = new Promise((r) => {
    resolve = r;
  });
  return { promise, resolve };
}

function loadBackground() {
  const source = fs.readFileSync(
    path.join(__dirname, "..", "extension", "background.js"),
    "utf8"
  );
  const pending = new Map();
  const setCalls = [];
  const removeCalls = [];
  const listeners = {};
  const context = {
    console: { log() {}, error() {} },
    browser: {
      webRequest: {
        onHeadersReceived: {
          addListener(fn) {
            listeners.headersReceived = fn;
          },
        },
        getSecurityInfo(requestId) {
          return pending.get(requestId).promise;
        },
      },
      storage: {
        session: {
          set(obj) {
            setCalls.push(obj);
            return Promise.resolve();
          },
          remove(key) {
            removeCalls.push(key);
            return Promise.resolve();
          },
        },
      },
      tabs: {
        onRemoved: {
          addListener(fn) {
            listeners.tabRemoved = fn;
          },
        },
      },
    },
  };
  vm.createContext(context);
  vm.runInContext(source, context);
  return { context, pending, setCalls, removeCalls, listeners };
}

function details(url, tabId) {
  return {
    type: "main_frame",
    url,
    tabId,
    requestId: url,
  };
}

test("extractOrganization handles quoted, escaped and plain DNs", () => {
  const { context } = loadBackground();
  const org = context.extractOrganization;
  assert.equal(
    org('CN=www.paypal.com,O="PayPal, Inc.",L=San Jose,ST=California,C=US'),
    "PayPal, Inc."
  );
  assert.equal(org("CN=x,O=DigiCert\\, Inc.,C=US"), "DigiCert, Inc.");
  assert.equal(org("CN=x,O=DigiCert\\2C Inc.,C=US"), "DigiCert, Inc.");
  assert.equal(org("CN=example.com"), null);
  assert.equal(org("CN=x,O=,C=US"), null);
  assert.equal(org(""), null);
  assert.equal(org(null), null);
  assert.equal(
    org("CN=Cloudflare TLS Issuing ECC CA 3,O=SSL Corporation,C=US"),
    "SSL Corporation"
  );
});

test("out-of-order getSecurityInfo responses: newest navigation wins", async () => {
  const { pending, setCalls, listeners } = loadBackground();
  const first = deferred();
  const second = deferred();
  pending.set("https://a.example/", first);
  pending.set("https://b.example/", second);

  const p1 = listeners.headersReceived(details("https://a.example/", 1));
  const p2 = listeners.headersReceived(details("https://b.example/", 1));

  second.resolve({ state: "secure" });
  await p2;
  first.resolve({ state: "secure" });
  await p1;

  assert.equal(setCalls.length, 1);
  assert.equal(setCalls[0]["tab-1"].url, "https://b.example/");
});

test("closing a tab removes its record and drops in-flight responses", async () => {
  const { pending, setCalls, removeCalls, listeners } = loadBackground();
  const inFlight = deferred();
  pending.set("https://a.example/", inFlight);

  const p = listeners.headersReceived(details("https://a.example/", 7));
  listeners.tabRemoved(7);
  inFlight.resolve({ state: "secure" });
  await p;

  assert.deepEqual(removeCalls, ["tab-7"]);
  assert.equal(setCalls.length, 0);
});
