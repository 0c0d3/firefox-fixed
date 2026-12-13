// FF-EV fork-lite: protocol defaults.
//
// Firefox 162 ALREADY implements DoH/TRR, ODoH (Oblivious DoH over
// Oblivious HTTP) and HTTP/3. This file only sets default preferences;
// it does not add protocol code.
//
// Loaded from defaults/pref/ inside omni.ja at startup.

// DoH (DNS over HTTPS): public Cloudflare resolver.
// mode 3 = DoH only (no native DNS fallback). If a network blocks the
// endpoint, use mode 2 (DoH with fallback) instead.
pref("network.trr.mode", 3);
pref("network.trr.uri", "https://cloudflare-dns.com/dns-query");

// ODoH (Oblivious DoH over Oblivious HTTP).
// The implementation exists in Firefox 162: network.trr.use_ohttp and
// network.trr.ohttp.{config_uri,relay_uri,uri} are real prefs in this
// binary. However, this distribution documents no public ODoH target or
// relay endpoints, and this plan does not invent URLs. Enable use_ohttp
// only after filling the three URIs with verified endpoints.
pref("network.trr.use_ohttp", false);
// pref("network.trr.ohttp.config_uri", "https://<relay>/ohttp-configs");
// pref("network.trr.ohttp.relay_uri", "https://<relay>/");
// pref("network.trr.ohttp.uri", "https://<target>/dns-query");

// HTTP/3 over QUIC (native in Firefox 162).
pref("network.http.http3.enable", true);
