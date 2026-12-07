# Reading a TCP Conversation

A TCP conversation is a small state machine with a very long memory. Each side
numbers the bytes it sends, acknowledges the bytes it receives, and advertises how
much more it is willing to accept. Almost every performance symptom you will meet
is a disagreement about one of those three numbers.

The trick to reading one is to stop reading packets and start reading the
conversation. Wireshark helps with this: right-click a packet and choose Follow →
TCP Stream, or set a display filter for one conversation and read top to bottom.
The rest of this chapter is what to look for once you do.

## The Handshake Is the Baseline

The first three packets establish everything that follows.

```text
client → server   SYN      seq=0        win=64240  mss=1460
server → client   SYN/ACK  seq=0 ack=1  win=65160  mss=1460
client → server   ACK      seq=1 ack=1  win=64240
```

Wireshark shows relative sequence numbers by default, which is why the values
look like small integers rather than the random 32-bit numbers on the wire. That
is a display convenience, not a property of the protocol. Turn it off only when
you need to match a capture against a log that printed absolute values.

Four things in the handshake are worth recording.

**The round-trip time.** The gap between the SYN and the SYN/ACK is one network
round trip with no application work in it. It is the cleanest latency measurement
you will ever get. If later packets are much slower than this, the network path is
probably not the explanation.

**The maximum segment size (MSS).** Each side announces the largest segment it
will accept. A path with a smaller MTU will usually show up as a lower MSS in the
SYN. If you see 1460 on one side and 1360 on the other, something in the path is
tunneling.

**Window scaling.** The window field is 16 bits, which caps it at 65,535 bytes.
The window scale option multiplies that by a power of two, and it is negotiated
once, in the handshake. A capture that starts after the handshake will show
windows with no scale and quietly mislead you about throughput.

**Timing options.** Timestamps and selective acknowledgements (SACK) are
negotiated here too. SACK is what makes recovery from multiple losses efficient;
if it is missing, retransmissions will be slower and more numerous.

::: note
If the capture begins mid-conversation, Wireshark cannot know the window scale or
the initial sequence numbers. It will still dissect the packets, but throughput
and relative sequence calculations may be wrong. Start captures before
reproducing the problem when you can.
:::

## Sequence, Acknowledgement, and What "In Flight" Means

Each byte in the stream has a number. A segment's sequence number is the number
of its first byte; its acknowledgement number is the next byte the sender expects.
The difference between the highest byte sent and the highest byte acknowledged is
the data in flight.

Throughput is bounded by two numbers: the window and the round-trip time.

```text
throughput ≤ window / RTT
```

A 64 KB window over a 100 ms path caps a single connection at roughly 5 Mbit/s,
no matter how fast the link is. This is why a transfer can be slow while the
interface counters show almost no utilization. It is also why window scaling
exists, and why a middlebox that strips the scale option can quietly ruin
performance for everyone behind it.

## Retransmissions Tell You Where, Not Why

A retransmission means a sender did not receive an acknowledgement in time. It
does not say which packet was lost, and it certainly does not say who is at fault.
Three patterns are worth separating.

**Timeout retransmission.** The sender waits, usually for a time based on the
measured RTT, then sends the same bytes again. The retransmission appears after a
visible pause and is followed by a jump in RTT. This pattern suggests a packet
was lost and nothing came back to say so.

**Fast retransmit.** Duplicate acknowledgements arrive — the receiver keeps saying
"still waiting for byte N" — and the sender retransmits without waiting for a
timer. The retransmission appears quickly, often within a few milliseconds. This
is TCP working as designed.

**Spurious retransmission.** The original packet did arrive, but the
acknowledgement was delayed or lost. Wireshark labels these when it can. A few are
normal; a stream of them suggests a broken middlebox or an overloaded receiver.

| What you see | Likely meaning | Where to look next |
|---|---|---|
| Retransmission after a pause | Loss with no feedback | Path, interface errors, police policies |
| Fast retransmit with duplicate ACKs | Loss detected by the receiver | Same, but recovery is working |
| Spurious retransmissions | Delayed or lost ACKs | Receiver load, capture point |
| Window drops to zero | Receiver application not reading | Receiver CPU, disk, thread pool |
| Many small segments | Nagle or application write pattern | Application code, TCP_NODELAY |
| RST at the end | Deliberate abort or firewall | Both endpoints, policy logs |

A useful discipline: count retransmissions as a fraction of segments, not as an
absolute. Twenty retransmissions in ten million packets is noise. Twenty in two
thousand is a different book.

## Zero Window Is an Application Problem

When a receiver's buffer fills, it advertises a zero window. The sender stops and
periodically probes with a one-byte segment to ask whether space has appeared.
From the network's point of view everything is working perfectly. From the
application's point of view, it has stopped reading.

If you see a zero window, stop looking at the network. Look at the process that
owns the socket: is it blocked on disk, on a lock, on a downstream service? The
packet capture has done its job by pointing at the right machine.

The same logic applies to a connection that stays open with no data for a long
time. An idle connection is not a fault. A connection that consumes a file
descriptor and never closes is.

## Reading a Capture With tshark

Wireshark is excellent for one conversation. `tshark` is better for counting
across many, and it fits in a script.

```bash
# Conversations, sorted by bytes, for a capture file.
tshark -r capture.pcap -q -z conv,tcp

# Per-second packet and byte rates for one host.
tshark -r capture.pcap -q -z io,stat,1,"ip.addr==10.0.4.17"

# Expert information: retransmissions, resets, zero windows.
tshark -r capture.pcap -q -z expert,error

# One conversation as fields, one line per packet.
tshark -r capture.pcap -Y 'tcp.stream == 3' \
  -T fields -e frame.time_relative -e ip.src -e tcp.seq \
  -e tcp.ack -e tcp.len -e tcp.window_size
```

The last command is the one worth memorizing. Timestamps, sequence numbers,
acknowledgements, and lengths in a plain table will answer most questions faster
than any GUI, and the output can be pasted into a ticket.

::: tip
Add `-n` to every tshark command. Without it, tshark performs reverse DNS lookups
for addresses in the capture, which can add seconds to a large file and can itself
change the behaviour you are trying to observe.
:::

## When the Capture Disagrees With the Application

Sooner or later the application log says a request took 2.4 seconds and the
capture says the response arrived in 40 milliseconds. Both can be true.

The application timestamp may be taken before the request is written to the
socket, or after a thread waits for a lock. The capture timestamp is taken when
the packet reaches the capture point. The gap between them is queueing,
scheduling, TLS work, and application code — all of which happen inside the host
and none of which appear on the wire.

This is not a reason to distrust either source. It is a reason to use them
together: the capture bounds the network contribution, and the application log
accounts for the rest. When the two disagree by seconds, you have found a
blocking call, not a bad cable.

## A Short Exercise

Take any capture you already have and answer these in order.

1. How many TCP streams does it contain?
2. Which stream transferred the most bytes?
3. What was the handshake RTT of that stream?
4. How many retransmissions did it have?
5. Did either side advertise a zero window?
6. Which side closed first, and with FIN or RST?

If you can answer all six without opening the packet list, you are reading
conversations rather than packets. That is the skill the rest of this book builds
on.
