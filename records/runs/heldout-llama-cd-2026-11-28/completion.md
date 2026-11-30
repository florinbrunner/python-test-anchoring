# Held-out Llama C/D completion

T078 finished scoring the frozen 600-request secondary run. The independently
checked join contains 300 C and 300 D scores with zero unresolved slots. The
registered A/B lineage remains in its own evidence custody. Use the pinned
C/D join as input to the separately registered secondary comparison.

| Allocation | Completed job | Scored requests |
| --- | --- | ---: |
| 01 | `7414761` | 36 |
| 02 | `7408962` | 96 |
| 03 | `7408963` | 96 |
| 04 | `7408964` | 96 |
| 05 | `7408965` | 96 |
| 06 | `7408966` | 96 |
| 07 | `7408967` | 78 |
| 08 | `7408968` | 6 |

Original job `7408961` timed out with 36 unattempted requests and no retained
course reservation. The owner authorized one replacement for those exact
slots. Allocation 01 uses that replacement. Allocation 08 contains only
the six separately frozen Mbpp/56 v2 slots, both conditions at each of three
seeds. All eight
completed allocations retained their own exact reservations.

The private handoff recorded completion at `2026-11-30T04:47:22.885946Z`.
Generation and release evidence, isolated assessment receipts, and the final
join remain available in private project custody. The scoped replacement
accounting, including the original timeout allocation, is recorded in #255.

## Evidence checksums

- Frozen C/D scope `c8b6e910c529d38c58ff9d652936e621e27704ac67c4c58c9d83cf05364a99b8` <!-- pragma: allowlist secret -->
- Verified scoring handoff `59e1cbf83755d79264753ded01098d8d1a7059b9bacb2667d1aba9d4d06b1937` <!-- pragma: allowlist secret -->
- Joined scoring evidence `fa31a72a15e6843d2c44d9e62cc2449cbe8acfb7d99a7a1a80578f3d57c90bb8` <!-- pragma: allowlist secret -->
- Private replay archive `d9c38faae92b80de73adec7aa85b034e34b43aec7cce773b2603fc4d20f6e4cd` <!-- pragma: allowlist secret -->
- Authenticated final PACE status `a618cea09647719c2c1454d681354889f2438d87658da757435d19a05aef7863` <!-- pragma: allowlist secret -->
