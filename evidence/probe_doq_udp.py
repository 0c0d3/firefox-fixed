#!/usr/bin/env python3
# DoQ reachability probe without a QUIC client.
# Sends a 1200-byte QUIC long-header packet with an unsupported version to
# UDP/853.  A QUIC server MAY answer with a Version Negotiation packet
# (RFC 9000 s5.2.2), which would prove a QUIC listener is there.  Without a
# real QUIC/TLS stack no DoQ handshake (ALPN "doq") is attempted.
import socket, struct, sys, time

HOST = "dns.adguard-dns.com"
PORT = 853

def main():
    infos = socket.getaddrinfo(HOST, PORT, socket.AF_UNSPEC, socket.SOCK_DGRAM)
    infos.sort(key=lambda i: (i[0] != socket.AF_INET,))  # prefer IPv4
    fam, stype, proto, canon, addr = infos[0]
    print(f"target {HOST}:{PORT} -> {addr[0]} (family {fam})")
    s = socket.socket(fam, socket.SOCK_DGRAM)
    s.settimeout(3)
    dcid = bytes(range(8))
    scid = bytes(range(8, 16))
    pkt = struct.pack("!BI", 0xC0, 0x0A0A0A0A) + bytes([len(dcid)]) + dcid \
          + bytes([len(scid)]) + scid
    pkt += b"\x00" * (1200 - len(pkt))
    print(f"sending {len(pkt)}-byte QUIC long-header datagram, version 0x0a0a0a0a (unsupported)")
    s.sendto(pkt, addr)
    t0 = time.time()
    try:
        data, peer = s.recvfrom(2048)
    except socket.timeout:
        print(f"RESULT: no reply after {time.time() - t0:.1f}s")
        return 2
    except ConnectionRefusedError as e:
        print(f"RESULT: ICMP port unreachable: {e}")
        return 3
    print(f"RESULT: got {len(data)} bytes from {peer[0]}:{peer[1]}")
    if len(data) >= 7 and (data[0] & 0x80) and data[1:5] == b"\x00\x00\x00\x00":
        n = data[5]
        off = 6 + n
        n2 = data[off]
        off += 1 + n2
        vers = [data[i:i + 4].hex() for i in range(off, len(data) - 3, 4)]
        print("Version Negotiation packet, offered versions:", vers)
    else:
        print("first bytes:", data[:16].hex())
    return 0

if __name__ == "__main__":
    sys.exit(main())
