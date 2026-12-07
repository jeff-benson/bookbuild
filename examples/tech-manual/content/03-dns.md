# When DNS Lies

DNS is the only part of the stack that routinely answers a question you did not
ask. You ask for `api.example.com`; the resolver asks a root server, then a TLD
server, then an authoritative server; one of those answers with a CNAME; the
resolver follows it; a search domain appends `.internal` to something you thought
was fully qualified; and forty milliseconds later you get an address that is
perfectly valid and completely wrong for this network.

The packet capture will show a clean query and a clean answer. The bug is in the
semantics, not the transport, which is why DNS incidents survive so many
"the network is fine" checks.

## The Resolution Path

Every lookup passes through more hands than most people expect.

```text
application
  → stub resolver (libc, systemd-resolved, nsswitch)
  → recursive resolver (ISP, corporate, 1.1.1.1)
  → root, TLD, authoritative servers
  → answer, cached at every layer on the way back
```

Each layer can cache, rewrite, or refuse. When two machines in the same office
get different answers for the same name, they are not necessarily misconfigured;
they may simply be talking to different resolvers, or the same resolver with
different views.

The first diagnostic question is therefore not "what does the record say?" but
"who answered, and from where?"

## Ask the Resolver Directly

`dig` prints the server, the answer, the TTL, and the flags. All four matter.

```bash
# What does the system's configured resolver say?
dig api.example.com

# Ask a specific server, bypassing local configuration.
dig @10.0.0.53 api.example.com

# Follow the delegation from the root, one step at a time.
dig +trace api.example.com

# Short answer only, for scripts.
dig +short api.example.com
```

The header of a `dig` response is worth reading properly.

| Field | Meaning | Why you care |
|---|---|---|
| `status` | NOERROR, NXDOMAIN, SERVFAIL | Distinguishes "no such name" from "resolver broke" |
| `flags` | `qr`, `aa`, `rd`, `ra`, `tc` | Shows authority, recursion, and truncation |
| `ANSWER` | The records returned | Includes CNAMEs you may not have expected |
| TTL | Seconds the answer may be cached | Explains why a fix has not taken effect |
| `SERVER` | Who answered | The most under-read line in the output |

A `SERVFAIL` is not the same as `NXDOMAIN`. `NXDOMAIN` says the name does not
exist and may be cached negatively. `SERVFAIL` says the resolver could not finish
the job, usually because an authoritative server is unreachable or DNSSEC
validation failed. Treating them as equivalent sends you looking for the wrong
bug.

::: warning
A resolver's cache will keep serving the old answer until the TTL expires,
including after you have fixed the zone. If the TTL is 3600, your fix is not
visible for an hour, and no amount of restarting the application will change
that. Lower the TTL before a planned change, not during the incident.
:::

## Names That Are Not Names

Three rewriting mechanisms cause most of the confusing answers.

**Search domains.** A resolver configured with `search corp.example.com` will try
`api` as `api.corp.example.com` before giving up. The query that succeeds may not
be the query you intended. In a capture, look at the actual QNAME on the wire, not
the name in your code.

**`ndots`.** The resolver decides whether to try a name as absolute or append a
search domain based on the number of dots it contains. A name with fewer dots than
the threshold gets the search list first. This is why `api.staging` can resolve to
production in one environment and to nothing in another.

**CNAME chains.** A CNAME says "look over there". The resolver follows it, and the
final answer may have a completely different TTL. When a name works from one
network and not another, print the whole chain with `dig +noall +answer` rather
than the short form.

```text
api.example.com.     300  IN  CNAME  api-lb.us-east-1.example.com.
api-lb.us-east-1...  60   IN  A      203.0.113.42
```

The 300-second TTL belongs to the CNAME. The 60-second TTL belongs to the address.
Cache behaviour follows the record you actually asked about, which may be neither
of the ones you were thinking of.

## Truncation and the UDP/TCP Switch

Classic DNS answers over UDP are limited to 512 bytes unless EDNS0 advertises a
larger buffer. When an answer does not fit, the server sets the truncation flag
(`tc`) and the resolver retries over TCP.

A capture that filters only `udp port 53` will show the truncated response and
then appear to go silent. The real answer is in the TCP stream that follows. This
is one of the most common reasons a DNS capture looks incomplete.

```bash
# Capture both transports, not just UDP.
sudo tcpdump -i en0 -n -s 0 -w dns.pcap 'port 53'
```

Large TXT records, DNSSEC signatures, and long CNAME chains all make truncation
more likely. If a name resolves from one resolver and not another, check whether
one of them is silently failing to retry over TCP.

## Split Horizon and the Network You Are On

Many organisations run internal and external views of the same zone. Inside the
office, `api.example.com` resolves to a private address. Outside, it resolves to a
public one. Both are correct.

This becomes an incident when a machine moves between networks — a laptop on VPN,
a container using the host's resolver, a vendor laptop on a guest network — and
keeps a cached answer from the other view. The symptom is a connection timeout to
an address that is reachable from somewhere else.

The diagnostic is to compare the answer with the network you are actually on, and
then to compare the resolver you are actually using.

```bash
# Which resolver is configured?
scutil --dns | head -20        # macOS
resolvectl status              # systemd
cat /etc/resolv.conf           # containers, older Linux

# Which server actually answered this name?
dig api.example.com | grep -A1 ';; SERVER'
```

::: note
Containers inherit DNS configuration in ways that surprise people. A container
started with the host network namespace uses the host resolver; one on a custom
bridge uses the daemon's resolver; one with a custom `resolv.conf` may use
neither. Always check inside the container that has the problem, not on the host.
:::

## Encrypted DNS Makes the Capture Smaller

DNS over HTTPS and DNS over TLS are good for privacy and inconvenient for
debugging. The query and answer are inside an encrypted stream, so a capture shows
a connection to a resolver and nothing else.

You can still learn a lot from the outside: which resolver is being contacted, how
often, how long each query takes, and whether failures correlate with a specific
destination. To see the names themselves you need logs from the resolver or the
client, not the wire.

This is a trade-off to make deliberately. If you operate the network and need to
debug it, keep an internal resolver that logs queries and point clients at it.
Privacy from the network operator and diagnosability by the network operator are
opposite properties.

## A DNS Debug Ladder

When a name does not work, climb these steps in order and stop at the first one
that fails.

1. **Does the name resolve at all?** `dig +short name`.
2. **Which server answered?** `dig name | grep SERVER`.
3. **Is the status what you expect?** NOERROR, NXDOMAIN, or SERVFAIL.
4. **Is there a CNAME you did not expect?** `dig +noall +answer name`.
5. **Is the answer stale?** Compare TTL and the record you changed.
6. **Does a different resolver agree?** `dig @1.1.1.1 name`.
7. **Does the authoritative server agree?** `dig +trace name`.
8. **Is the query even leaving the host?** Capture `port 53` and look at QNAME.

Most incidents end at step two or step four. The ones that do not are usually
split horizon, truncation, or an application that is not using the resolver you
think it is.

## The Part That Is Not DNS

A name that resolves correctly can still fail to connect. Before blaming
resolution, confirm that the address in the answer is the address the application
actually used. Connection pools, keep-alive, HTTP/2 connection reuse, and
client-side caches can all hold an old address long after the record has changed.

The capture settles it. If the SYN goes to the old address, DNS is not your
problem; the client's cache is. If the SYN goes to the new address and times out,
DNS did its job and the path did not.
