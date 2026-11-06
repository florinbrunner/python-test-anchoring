# Buggy Implementation Context in Python LLM Test Generation

Private Georgia Tech CSE 8803 project, Team 18: Aarnav Parikshat Sawant,
Christopher Blanchard Linder Jr., and Florin Dominik Brunner.

We study whether showing an LLM a buggy Python implementation changes the quality
of its generated tests. The original A/B comparison and decision rule remain the
primary study, with the approved replacement of Qwen by Llama 3.1-8B and Mistral 7B-v0.3 as the second family. Length/content controls, multiple buggy implementations, and direct
assertion evidence address the instructor's feedback as secondary analyses.

**Status:** repository and coordination setup; no research results yet. The user
reported on November 6 that this is the starting point, with about 32 hours remaining
before the extended milestone. That extension is accepted as stated.

## Start here

1. Read [the source review](docs/research/requirements.md),
   [the 32-hour milestone plan](docs/operations/milestone-plan.md), and
   [the implementation plan](docs/operations/implementation-plan.md).
2. Follow [team onboarding](docs/operations/onboarding.md) and
   [the agent contract](AGENTS.md). Codex uses AGENTS.md; Claude Code imports it
   through CLAUDE.md. Each person supplies their own credentials and subscriptions.
3. Browse [GitHub Issues](https://github.com/florinbrunner/python-test-anchoring/issues).
   Use the [ready queue](https://github.com/florinbrunner/python-test-anchoring/issues?q=is%3Aopen+label%3Astate%3Aready) or [owner inbox](https://github.com/florinbrunner/python-test-anchoring/issues?q=is%3Aopen+label%3Aowner-inbox).
   Claims always use the atomic ledger, not Issue assignment or labels.

```sh
# Development requires Python 3.12, Git, and authenticated GitHub CLI.
git clone https://github.com/florinbrunner/python-test-anchoring.git
cd python-test-anchoring
make bootstrap
make check
python3 -m coordination.cli status
```

The queue client has no third-party Python dependencies. It verifies GitHub server
time and uses non-force ref updates to serialize claims across machines. See
[coordination design](docs/operations/coordination.md) for failure handling and
its limits. No worker loop or research job starts automatically.

Florin leads the project; his Codex owns review and integration. See the
[lean review/recovery rules](docs/operations/review-and-integration.md). Target a complete
submission-ready package by **November 19**, with **November 26** the latest recovery
target before the December 3 deadline.

## Work and evidence

| Area | Entry point |
| --- | --- |
| Primary protocol and amendments | [Research protocol](docs/research/protocol.md) |
| All-feedback design | [Secondary design](docs/research/feedback-design.md) |
| Accountable humans and decisions | [Owner register](docs/operations/owners.md) |
| Rules enforced by code vs review | [Enforcement map](docs/operations/enforcement.md) |
| Compute and isolation | [Infrastructure plan](docs/operations/infrastructure.md) |
| Simulated failures and preemptions | [Simulation register](docs/simulations/README.md) |
| Deliverables and rubric | [Requirements](docs/research/requirements.md) |
| AI assistance and attribution | [AI record](records/ai-use.md) |

The source PDFs/RTF are preserved unchanged in this private repository; their
SHA256 values are checked in CI. No open-source license is granted at setup.
Third-party materials retain their original terms. Keep course materials private.

## Reproducing research results

There are no results to reproduce yet. `make check` verifies **setup tooling only**.
T003/T005/T021 implement and verify generation, scoring and headline reproduction.
The eventual README must give exact commands to reconstruct the headline number
from retained outputs, plus a separate full-generation path. A passing setup check
must never be presented as validation of the research harness.

Repository quality, branch/commit conventions, documentation and storage disposition
are defined in [repository standards](docs/operations/repository-standards.md). Run
`make bootstrap`, `make check`, `make audit` and `make housekeeping` before operating.
