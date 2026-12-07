# Appendix A: The Field Checklist {.unnumbered}

Print this page. It is deliberately short enough to read while a system is on
fire.

## Before You Capture

- [ ] State the question in one sentence.
- [ ] Decide what a useful answer would look like.
- [ ] Choose the vantage point that can see it.
- [ ] Check that clocks on both ends are within a few milliseconds.
- [ ] Confirm you have permission to capture on this network.
- [ ] Estimate capture size: rate × duration × number of files.
- [ ] Make sure the capture is already running before you reproduce.

## While You Capture

- [ ] Note the wall-clock time you started.
- [ ] Note the exact action you took to reproduce the problem.
- [ ] Keep a filter slightly wider than the question.
- [ ] Watch for dropped packets in the capture tool's own counters.
- [ ] Stop as soon as the event happens.

## While You Read

- [ ] Count streams before reading any of them.
- [ ] Pick the stream that matters and follow it end to end.
- [ ] Record the handshake RTT.
- [ ] Count retransmissions as a fraction, not a total.
- [ ] Check for zero windows before blaming the path.
- [ ] Check which side closed first, and how.
- [ ] Compare the capture timestamp with the application's timestamp.
- [ ] Look at the QNAME on the wire, not the name in the code.

## Before You Conclude

- [ ] Write down what the capture proves.
- [ ] Write down what it cannot prove.
- [ ] Identify the second vantage point that would confirm it.
- [ ] Attach the capture file, not a screenshot of it.

## Symptom to First Check

| Symptom | First thing to check | Usually means |
|---|---|---|
| Connection times out | Where the SYN goes | Routing, firewall, wrong address |
| Connection refused quickly | RST from which host | Nothing listening, policy reject |
| Slow first byte only | Handshake RTT and TLS timing | Path latency or server work |
| Slow throughout transfer | Window size and RTT | Bandwidth-delay product or loss |
| Random stalls | Retransmission pattern | Loss, duplex mismatch, bufferbloat |
| Works internally, not externally | Split horizon DNS | Wrong view of the zone |
| Works after restart | Cached address or connection | Client-side DNS or pool |
| Intermittent across many clients | Capture point drops | Mirror oversubscription |

## The Three Sentences

Every incident note should contain these, in this order:

1. **Observation.** What the capture shows, with numbers.
2. **Interpretation.** What that pattern usually means, stated as a hypothesis.
3. **Next step.** The smallest action that would confirm or refute it.

If you cannot write the first sentence without adjectives, you are not finished
reading the capture.
