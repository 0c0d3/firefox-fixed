#!/usr/bin/env bash
# Tooling inventory for Track R (DoQ).  Read-only; no network access.
set -u
section() { printf '\n===== %s =====\n' "$1"; }

section "DoQ-capable CLI clients"
for t in kdig doggo q dnslookup quic_client h3client; do
  if command -v "$t" >/dev/null 2>&1; then echo "$t: $(command -v "$t")"; else echo "$t: absent"; fi
done

section "dig"
if command -v dig >/dev/null 2>&1; then
  dig -v 2>&1
  echo "--- QUIC/DoQ option in dig? ---"
  dig -h 2>&1 | grep -i -E "quic|doq" || echo "(no QUIC/DoQ option; dig has +tls and +https only)"
else
  echo "dig: absent"
fi

section "OpenSSL"
openssl version 2>&1
echo "--- QUIC option in s_client? ---"
openssl s_client -help 2>&1 | grep -i quic || echo "(no QUIC option in OpenSSL 3.0 s_client)"

section "curl"
curl --version 2>&1 | head -2
echo "--- protocol features ---"
curl --version 2>&1 | grep -i "^Protocols\|^Features" || true
curl --version 2>&1 | grep -qi http3 && echo "HTTP/3: yes" || echo "HTTP/3: no"

section "Python QUIC libraries"
python3 - <<'EOF'
for mod in ("aioquic", "quic", "dnspython"):
    try:
        __import__(mod)
        print(f"{mod}: importable")
    except Exception:
        print(f"{mod}: absent")
EOF

section "Firefox build toolchain"
for t in clang clang++ rustc cargo mach; do
  if command -v "$t" >/dev/null 2>&1; then echo "$t: $(command -v "$t")"; else echo "$t: absent"; fi
done
command -v g++ >/dev/null 2>&1 && echo "g++: $(g++ --version | head -1)"

section "Disk"
df -h / | tail -1
