# Capturing Traffic Without Breaking Things

The ticket said the API was slow. The dashboard said the network was fine. Both
were right, in the narrow way that dashboards are usually right: the interface
was not saturated, the error rate was zero, and the latency graph was a flat line
drawn at a resolution too coarse to show anything smaller than a second.

What settled it took nine minutes and one command. A capture on the application
host showed the request leaving immediately, the response arriving 2.4 seconds
later, and — in between — a single retransmission followed by a long stall. The
network was not slow. One conversation was losing packets in a way that the
aggregate graphs had been politely averaging away.

That is the argument this book is about. A capture is not a magic view of
everything. It is a small, honest record of what one machine saw, taken at a
particular place, for a particular reason. Get those three things right and most
network disputes stop being disputes.

## Start With a Question

A capture without a question becomes a folder of packets nobody opens again. The
question does not have to be sophisticated. It only has to be specific enough to
tell you where to stand and when to stop.

Useful questions sound like this:

- Did the request leave this host, and when?
- Did a response come back at all?
- Which side ended the connection first?
- Is the delay before the first byte, or spread across the transfer?
- Does the same request succeed from a different network?

Each one implies a place to capture and a filter to apply. "The network is slow"
implies neither.

::: tip
Write the question down before you start. If the capture answers it, stop. If it
does not, you have learned that your question was aimed at the wrong place, which
is still progress.
:::

## Choose the Vantage Point

Every capture is taken from somewhere, and that somewhere decides what you can
see. There are four places worth knowing.

**On the host itself.** You see exactly what the application sent and received,
including localhost traffic that never touches a wire. This is the best place to
answer "did we send it?" It cannot tell you what happened in between.

**On a switch port mirror.** You see traffic between other machines, but only
what the switch chooses to copy. Oversubscribed mirrors drop packets silently,
and the drops happen exactly when traffic is busiest, which is when you need the
capture most.

**On a tap.** A physical tap copies the signal without the switch's scheduling
decisions. This is the most trustworthy vantage point and the least convenient.
If the answer must hold up in an argument, a tap is worth the drive.

**In the cloud.** Provider flow logs and packet mirrors are convenient but
aggregated, sampled, or both. They are excellent for direction and volume and
poor for timing.

| Vantage point | Sees | Misses | Trust |
|---|---|---|---|
| Host capture | What this host sent and received | The path, other hosts | High |
| Switch mirror | Selected traffic on a port | Drops under load | Medium |
| Physical tap | Everything on that link | Other links | High |
| Cloud flow logs | Metadata, sampled | Payload, fine timing | Low for timing |

Pick the vantage point closest to the question. If the question is about the
application, capture on the host. If it is about the path, capture at both ends
and compare. If it is about a provider, assume you will need their data and ask
early.

## Capture Filters Are Not Display Filters

Two different languages get called "filters" and confusing them wastes afternoons.

A **capture filter** is applied by the kernel before packets are written. It is
compiled from Berkeley Packet Filter (BPF) syntax, it is fast, and it is
destructive: anything it rejects is gone. A capture filter is how you avoid
recording the entire backup job while waiting for one HTTP request.

A **display filter** is applied after the fact, in Wireshark or `tshark`. It can
use any field the dissector understands, it is slower, and it never loses data.
This is where you refine.

The safe pattern is to capture a little more than you think you need, then filter
down. Storage is cheap; a second capture during an intermittent failure is not.

| Want | Capture filter (BPF) | Display filter |
|---|---|---|
| One host | `host 10.0.4.17` | `ip.addr == 10.0.4.17` |
| One port | `tcp port 443` | `tcp.port == 443` |
| One subnet | `net 10.0.4.0/24` | `ip.addr == 10.0.4.0/24` |
| Exclude noise | `not port 22` | `!(tcp.port == 22)` |
| DNS only | `udp port 53` | `dns` |

A capture filter that is too clever is a classic self-inflicted wound. `tcp port
443 and host 10.0.4.17` will miss the DNS lookup that made the connection
possible, and the DNS lookup is frequently the answer.

```bash
# Capture on one interface, full packets, no name resolution, to a file.
sudo tcpdump -i en0 -n -s 0 -w /tmp/capture.pcap 'host 203.0.113.10 and tcp port 443'

# Same, but also keep the DNS queries that led there.
sudo tcpdump -i en0 -n -s 0 -w /tmp/capture.pcap \
  '(host 203.0.113.10 and tcp port 443) or udp port 53'
```

The `-s 0` matters. Older defaults truncated packets to 68 bytes, which is enough
for headers and useless for payload. Modern tcpdump defaults to the full packet,
but being explicit costs nothing and prevents a surprising capture from an old
box.

## Keep the Capture Running

Intermittent problems need a capture that is already running when the problem
arrives. Two idioms cover almost every case.

The first is a ring buffer: a fixed number of files, each a fixed size, with the
oldest overwritten. Disk use is bounded by construction.

```bash
sudo tcpdump -i en0 -n -s 0 -w /var/tmp/ring.pcap \
  -C 100 -W 20 'tcp port 443'

# -C 100  rotate after 100 MB (~100,000,000 bytes)
# -W 20   keep 20 files, then overwrite the oldest
```

The second is time-based rotation, which is better when you know when the problem
happens but not how much traffic it produces.

```bash
sudo tcpdump -i en0 -n -s 0 \
  -w /var/tmp/cap-%Y%m%d-%H%M.pcap \
  -G 300 -z gzip 'tcp port 443'

# -G 300     start a new file every 300 seconds
# -z gzip    compress each finished file
```

::: warning
A ring buffer on a busy 10 Gb link will fill in seconds. Calculate the rate before
you walk away: bytes per second times rotation seconds, times the number of files.
If the arithmetic says the buffer holds ninety seconds, it does not matter that it
holds twenty files.
:::

## Time Is Evidence

Every packet carries a timestamp, and every timestamp is only as good as the
clock that produced it. If two hosts disagree by two seconds, a capture taken on
each will appear to show responses arriving before requests were sent. That is
not a network problem; it is a clock problem, and it will make you doubt your own
eyes.

Before comparing captures from two machines, check their clocks. On Linux,
`chronyc tracking` or `timedatectl` will tell you the offset in milliseconds. A
few milliseconds is fine for most debugging. Hundreds of milliseconds is enough to
invalidate any conclusion about latency.

::: note
Capture timestamps are taken when the packet reaches the capture point, not when
the application wrote it. The gap between those two moments is itself a useful
measurement — and a common source of confusion when application logs and packet
timestamps disagree.
:::

## What a Capture Cannot Tell You

A capture is evidence, not omniscience. It cannot show you:

- **What was dropped before it arrived.** A missing packet in a capture is either
  lost upstream or never sent. Only a second vantage point distinguishes them.
- **Payload that is encrypted.** You will see the handshake, the timing, and the
  sizes. That is often enough.
- **What the NIC did before the kernel saw it.** Checksum and segmentation
  offload can make outgoing packets look invalid or impossibly large in a
  capture. Both are artifacts of where the capture was taken, not faults.
- **Why.** It can show a retransmission. It cannot show the congested queue, the
  flapping link, or the policy change that caused it.

## The First Fifteen Minutes

When a capture is the right tool, this sequence gets to a useful answer quickly.

1. State the question in one sentence.
2. Pick the vantage point that can answer it.
3. Capture with a filter slightly wider than the question.
4. Reproduce the problem while the capture runs.
5. Stop the capture as soon as it happens.
6. Count before you read: how many packets, how many conversations, how long.
7. Follow one conversation end to end before looking at aggregates.
8. Write down what the capture proves and what it does not.

The rest of this book is mostly step seven. Once you can read a single TCP
conversation without losing your place, the aggregate graphs become what they
always should have been: an index into the conversations worth reading.
