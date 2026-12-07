# Appendix B: Filter Cheat Sheet {.unnumbered}

Two languages, two purposes. Capture filters run before anything is written and
discard what they reject. Display filters run afterwards and never lose data.

## Capture Filters (BPF)

| Goal | Filter |
|---|---|
| One host | `host 10.0.4.17` |
| One host, one port | `host 10.0.4.17 and tcp port 443` |
| A subnet | `net 10.0.4.0/24` |
| Everything except SSH | `not tcp port 22` |
| DNS, both transports | `port 53` |
| DNS over TLS | `tcp port 853` |
| ICMP only | `icmp or icmp6` |
| One MAC address | `ether host aa:bb:cc:dd:ee:ff` |
| TCP handshake only | `tcp[tcpflags] & tcp-syn != 0` |
| VLAN-tagged | `vlan and host 10.0.4.17` |

## Display Filters

| Goal | Filter |
|---|---|
| One address | `ip.addr == 10.0.4.17` |
| One conversation | `tcp.stream == 3` |
| One port | `tcp.port == 443` |
| Retransmissions | `tcp.analysis.retransmission` |
| Zero window | `tcp.analysis.zero_window` |
| Resets | `tcp.flags.reset == 1` |
| DNS failures | `dns.flags.rcode != 0` |
| TLS handshake | `tls.handshake.type == 1` |
| HTTP errors | `http.response.code >= 400` |
| Large packets | `frame.len > 1400` |

## tshark One-Liners

```bash
# Top talkers by bytes.
tshark -r cap.pcap -q -z conv,ip

# TCP conversations with retransmission counts.
tshark -r cap.pcap -q -z expert,warn

# HTTP requests and response codes.
tshark -r cap.pcap -Y http.request -T fields \
  -e frame.time_relative -e http.host -e http.request.uri

# TLS server names (SNI) without decryption.
tshark -r cap.pcap -Y 'tls.handshake.extensions_server_name' \
  -T fields -e tls.handshake.extensions_server_name | sort -u

# DNS queries and answers as a table.
tshark -r cap.pcap -Y dns -T fields \
  -e frame.time_relative -e dns.qry.name -e dns.a
```

## dig One-Liners

```bash
dig +short example.com                     # address only
dig +noall +answer example.com             # records, no header
dig +trace example.com                     # follow the delegation
dig @10.0.0.53 example.com                 # ask a specific server
dig +norecurse @a.iana-servers.net example.com   # ask authoritatively
dig -x 203.0.113.42                        # reverse lookup
dig +dnssec example.com                    # request DNSSEC records
```

## Conversion Notes

- `tcpdump -nn` disables both name resolution and port-name resolution. Use both
  when you want numbers to stay numbers.
- `tshark -n` disables resolution. Without it, large captures can pause for
  seconds while lookups time out.
- `-s 0` captures the full packet. Older defaults truncated at 68 bytes.
- `-i any` works on Linux and captures every interface, but the link-layer header
  may be synthetic. Prefer a named interface when you need MAC addresses.
