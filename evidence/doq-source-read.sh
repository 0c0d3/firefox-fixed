#!/usr/bin/env bash
# Source-read evidence for Track R (DoQ in Firefox). Read-only greps.
set -u
SRC=/tmp/opencode/firefox-src/firefox-main
cd "$SRC" || exit 1

section() { printf '\n===== %s =====\n' "$1"; }

section "1. DoQ mentions in netwerk (tests excluded)"
grep -rn -i "doq" netwerk --include=*.cpp --include=*.h --include=*.idl --include=*.rs --include=*.js 2>/dev/null | grep -v "/test" || true

section "2. TRR request lifecycle (netwerk/dns/TRR.cpp)"
grep -n "TRR::SendHTTPRequest\|AsyncOpen(this)\|TRR::OnDataAvailable\|TRR::OnStopRequest\|TRR::On200Response\|TRR::ReturnData\|TRR::FollowCname\|TRR::Cancel\|TRR::Run" netwerk/dns/TRR.cpp

section "3. DNS message ID is already 0 (RFC 9250 s4.2.1)"
sed -n '397,406p' netwerk/dns/DNSPacket.cpp

section "4. DNSPacket has no 2-octet length framing and a 3200-byte cap (RFC 9250 s4.2/s4.6)"
grep -n "MAX_SIZE" netwerk/dns/DNSPacket.h netwerk/dns/DNSPacket.cpp
sed -n '340,355p' netwerk/dns/DNSPacket.cpp

section "5. TRR prefs already in StaticPrefList.yaml"
grep -n "name: network.trr" modules/libpref/init/StaticPrefList.yaml | head -70
printf -- '--- count: '
grep -c "name: network.trr" modules/libpref/init/StaticPrefList.yaml

section "6. TRR URI must be https today (TRRServiceBase::ProcessURITemplate)"
sed -n '41,56p' netwerk/dns/TRRServiceBase.cpp

section "7. neqo is vendored (raw QUIC transport available)"
grep -n "^name = \|^version = " third_party/rust/neqo-transport/Cargo.toml | head -4
ls third_party/rust | grep neqo

section "8. neqo_glue only accepts ALPN h3 (no doq)"
sed -n '527,540p' netwerk/socket/neqo_glue/src/lib.rs

section "9. HTTP/3 drives neqo over an nsIUDPSocket (model for a DoQ driver)"
grep -n "NeqoHttp3Conn::Init\|SyncListen\|RecvWithAddr\|SendWithAddress" netwerk/protocol/http/Http3Session.cpp netwerk/protocol/http/HttpConnectionUDP.cpp | head -20

section "10. nsIDNSService ResolverMode (TRR modes)"
grep -n "cenum ResolverMode" -A10 netwerk/dns/nsIDNSService.idl

section "11. USED_PRIVATE_DNS already anticipates DoQ"
grep -n "USED_PRIVATE_DNS" -B6 -A1 netwerk/socket/nsISocketProvider.idl
