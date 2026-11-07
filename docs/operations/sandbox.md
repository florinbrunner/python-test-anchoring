# Execution boundary and current no-go

T002 is **incomplete**. The implementation prepares exact input bytes, validates
execution records and supports fixed trusted Docker probes and an image-baked toy
pytest demonstration. It does not accept arbitrary suites. `execute()` always returns `infrastructure_error` with reason
`unverified_boundary`; no configuration or environment flag enables execution.
No generated suite or adversarial program has run on this Mac or in CI.

## Initial runtime observation on November 6, 2026

Read-only `docker version`, `docker info`, context inspection and image metadata
identified Docker Desktop 4.38.0 (181591), Engine 27.5.1, runc 1.1.12 and kernel
6.12.5-linuxkit. The explicit local `desktop-linux` context uses a Unix socket.
The daemon then reported `name=seccomp,profile=unconfined` and `name=cgroupns`.
A cached `python:3.12-slim` image reported Python 3.12.15. Its presence does not
establish a pinned, audited sandbox environment or a usable isolation boundary.
The updated observations and upgrade receipt are in
[status.json](../../config/sandbox/status.json); the initial versions remain above.

Docker's [CVE-2025-9074 advisory](https://docs.docker.com/security/security-announcements/#docker-desktop-4443-security-update-cve-2025-9074)
reports that affected containers could reach the Engine without a socket mount;
Docker Desktop 4.44.3 fixes that issue. The observed server predates that fix.
The [runc CVE-2025-52881 advisory](https://github.com/opencontainers/runc/security/advisories/GHSA-cgrx-mc8f-2prm)
also includes the observed runc version in its affected range. No exploitability
claim for a proposed restricted configuration is made: its mitigations have not
been verified. These findings rejected that initial runtime for T002.
The cited patched versions are specific advisory fixes, not a complete safety baseline.

A read-only inventory found eight running containers: `tid-test-pg` and
`tid-test-pg-55433` through `tid-test-pg-55439`. Seven reported 2 days uptime and
the last reported 45 hours. Compose project labels were empty; T+ID ownership is
inferred from names. A Docker restart or upgrade could disrupt these workloads.
During that initial preflight, no containers, images, daemon settings, services or
shared assets were changed. The lead deferred runtime changes until the owner
decision and coordination described below.

Run the repeatable negative preflight from the checkout root:

```sh
python3 -m src.test_anchoring.execution.preflight
```

It inspects only local Docker metadata, emits a structured refusal and exits 1.
Missing Docker, an unreachable daemon, malformed metadata, a remote endpoint or
unknown versions cannot produce a successful preflight. Even a newer server
returns a refusal because metadata is not live boundary verification. The version
checks cover the named advisories only and require review before a future run.

## Coordinated upgrade and restoration on November 6

Florin selected the Docker upgrade in [O007](https://github.com/florinbrunner/python-test-anchoring/issues/53).
T+ID is managed in Claude App. Its existing operations owner confirmed no active
local consumers, held new Docker jobs and stopped its watchdog for the maintenance
window at 7:15 p.m. ET. The course lead then used the official `docker desktop update`
command to install Docker Desktop 4.98.0 (245422). No acceptance flag, manual data
migration, pruning, container recreation or remote infrastructure change was used.

The separately downloaded official Apple silicon installer matched Docker's SHA256,
and both that app and the installed app passed signature verification and Apple
notarization assessment with Docker Inc Team ID `9BNSXJN65R`. The resulting runtime
reports Engine 29.9.2, runc 1.5.2, kernel 7.0.14-linuxkit and built-in seccomp.
The compact receipt and version-specific vendor installer/checksum URLs are retained
in [status.json](../../config/sandbox/status.json). The measured SHA256 is retained
in [O007's completed upgrade receipt](https://github.com/florinbrunner/python-test-anchoring/issues/53).

All eight PostgreSQL containers restarted automatically. Their exact container IDs,
image IDs, mounts, port bindings and restart policies match the pre-upgrade inventory.
The base instance uses a data volume. The seven port-suffixed instances instead
use a 1 GiB tmpfs at `/var/lib/postgresql/data`; their temporary database contents
reset during restart. The comparison establishes unchanged container configuration
and volume identity, not byte preservation of database contents. T+ID had confirmed
these lane databases had no active consumers and were safe to restart.
Its bounded read-only SQL identity/readiness check passed on ports
55432–55439 before and after the update. At 7:24 p.m. ET, its operations owner also
confirmed all eight databases healthy, the watchdog restored and the hold lifted.
The installer was detached and temporary installer/inventory files were disposed of
after this durable receipt and restoration verification; no vague backup was created.

The original runtime-version blocker is resolved. The current metadata preflight
still refuses execution because no independently verified backend exists. A patched
runtime and successful database restoration are not sandbox acceptance or research
evidence. Per-container isolation, explicit resource controls and live boundary
verification below remain required before any generated source executes.

## Implemented contract

[Preparation](../../src/test_anchoring/execution/preparation.py) accepts only raw
immutable bytes for one suite and one implementation, hashes each byte sequence
with SHA256 and packages them as `test_suite.py` and `implementation.py`. It does
not decode, parse, normalize, trim or repair either source. No evaluator-only
reference label, task path, witness, hidden test or sibling implementation enters
this package. Retain the original generation artifact separately. The 128 KiB
per-file preparation guard raises an error for oversized input; this is a caller
error requiring disposition, not an automatically assigned model zero.

[Evidence](../../src/test_anchoring/execution/contract.py) uses these fields:
`status`, `collected`, `passed`, `failed`, `skipped`, `trusted_outer_completion`,
`suite_sha256`, `implementation_sha256`, `runtime_provenance` and `reason`.
Status is `passed`, `failed`, `invalid`, `timeout` or `infrastructure_error`.
The scoring adapter must keep infrastructure errors unresolved and perform
independent valid-input/designated-defect attribution. An execution failure alone
is not evidence that the designated defect was exposed.

The classifier consumes synthetic or future trusted outer observations, never a
suite's stdout as authority. It checks containment, environment freshness, cleanup
and observer health before assigning model outcomes. Missing evidence at any of
those boundaries is an infrastructure error, including missing cleanup after a
timeout. `trusted_outer_completion` means that the outer observer established the
final disposition, including a verified kill; it does not mean the suite finished
normally. Missing outer disposition stays unresolved infrastructure. The separate
`suite_completed` observation records normal suite completion. A zero exit without
suite completion is invalid once the outer disposition is established. Every status,
including infrastructure errors, requires nonempty runtime provenance. Completed outcomes
require 1–10 collected cases and exhaustive counts. Empty, malformed, forbidden,
over-limit, incomplete and skipped suites are invalid; timeout stays separate.
The proposed development rule rejects any skipped case, including skipped-only
suites; skip/xfail, loops, randomization and forbidden constructs still require a
reviewed development freeze before research scoring. This classifier does not
recognize forbidden source or provide an AST safety guarantee.

Observation flags and counts cannot authenticate an untrusted report. A future
backend must establish the origin and integrity of its completion evidence outside
the untrusted process. The current API deliberately has no backend adapter that
could turn a caller-supplied `boundary_verified` flag into permission to execute.

## Trusted boundary probe on November 6

[docker_probe.py](../../src/test_anchoring/execution/docker_probe.py) implements a real
create/inspect/start/remove lifecycle for the fixed [probe](../../config/sandbox/probe.py).
It accepts no caller source, command, image, environment or mount. Its result is
engineering evidence for this exact runtime, image and policy; it is not a model
pilot, research result or acceptance of arbitrary Python execution.

Read-only capacity inspection found 14 Docker CPUs, 12.53 GB of VM memory and
24 GiB of free host disk. The eight T+ID containers used about 982 MiB combined
and less than 0.3% of one CPU at observation. The course runner serializes its
containers across worktrees and refuses admission while another T002-labelled
container exists. These readings do not reserve shared VM capacity. No existing
container or daemon setting was changed.

The project images use official Python 3.12.16 arm64 by digest and the separately
registered, hash-checked [sandbox lock](../../requirements/sandbox.txt). All five
locked packages passed strict dependency audit. Python/base-image licenses remain
upstream; pytest, pluggy and iniconfig use MIT, packaging uses Apache-2.0/BSD-2-Clause,
and Pygments uses BSD-2-Clause. [image.json](../../config/sandbox/image.json) and
[toy-bug-image.json](../../config/sandbox/toy-bug-image.json) bind the immutable
image IDs and exact Dockerfile, probe, lock and selected fixture hashes. The runner
checks those hashes before launch. This is not a complete OS vulnerability audit.

The actual container settings enforce 1 CPU, 256 MiB memory with no swap, 32
processes, a read-only root and a 16 MiB tmpfs. The outer observer caps combined
output at 64 KiB and starts its 10 s deadline before attaching/starting the container.
Timeout, output overflow or attach failure immediately requests removal of the
exact container ID. A successful daemon query must then confirm absence; missing
cleanup stays an infrastructure failure. Live resource-exhaustion checks remain
outstanding.

The fixed policy uses UID/GID 65532, no capabilities, no new privileges, disabled
daemon logging, private IPC without `/dev/shm`, network mode `none` and an explicit
default-deny arm64 seccomp profile. The profile denies sockets, process creation,
namespace changes and privileged kernel interfaces. There are no host mounts,
volumes or device requests. A clean Docker client configuration prevents proxy
environment injection; the probe receives only four fixed environment variables.
The runner verifies Docker's effective configuration before start. The trusted
probe then checks cgroups, UID/capabilities, privilege/seccomp state, mount flags,
socket denial, root-write denial, active network interfaces, routes and a tiny
temporary-file round trip.

Two initial probes failed on an inaccessible `/root/.aws` path; another failed
because the kernel exposes inactive tunnel interfaces with `network=none`. The
corrected probe checks active interfaces and IPv4 routes, with independent socket
denial. Those corrections added no seccomp allowance. The later trusted pytest
demonstration adds only `chdir`, approved for working-directory management within
the existing filesystem boundary; both image probes must pass under that profile.
Every attempted probe container was removed
and its absence verified. The successful [receipt](../../config/sandbox/probe-receipt.json)
records exact provenance and effective limits. The current course images are retained
for independent review; older course image IDs were removed after checking ownership.

Florin/T002 owns these course images and their build inputs. Retain them while
this pinned fixture is current, then remove only verified course-owned superseded
images. Never prune shared T+ID images, volumes or build caches. Temporary build
contexts and duplicate lock copies are removed after the recorded image is built.

Run the fixed probe after reviewing the pinned image and current spare capacity:

```sh
python3 -m src.test_anchoring.execution.docker_probe
```

To rebuild each image, assemble a separate minimal temporary context:

| Repository source | Build-context name |
| --- | --- |
| `config/sandbox/Dockerfile`, `.dockerignore`, `probe.py`, `toy_runner.py` | Same filename |
| `requirements/sandbox.txt` | `requirements.txt` |
| `config/sandbox/toy_suite.py.txt` | `test_suite.py.txt` |
| Exactly one of `toy_reference.py.txt` or `toy_bug.py.txt` from `config/sandbox/` | `implementation.py.txt` |

Build with label `org.gatech.team18.task=T002`. Review and record each new immutable
image ID and exact source hashes in `image.json` or `toy-bug-image.json`. Never put
both implementations in one context or image. A mutable tag does not authorize
execution. Remove temporary contexts afterward; retain only the current owned images.

## Fixed trusted toy harness

The [toy runner](../../config/sandbox/toy_runner.py) runs the same three literal
tests against one image-baked implementation of `is_nonnegative(int)`. The reference
uses `>= 0`; the known toy bug uses `> 0`. The suite checks -1, 0 and 7, so the
expected reference result is three passes and the expected bug result is two passes
with the zero-input assertion failing. This hand-authored engineering example is
not a dataset task and has no model generation or claimed two-human validation.

The two images share their Python/pytest layers but contain only their selected
neutral-named implementation, the identical suite and trusted runner. Container
arguments and environment are identical. The outer observer chooses the immutable
image; neither an inner mode flag nor a sibling implementation is exposed.
The runner copies exact source bytes into `/tmp`, disables external configuration
and plugin discovery, then invokes real pytest. Its trusted reporter records every
setup/call/teardown outcome and completion. Trust applies only to these reviewed,
image-bound source bytes; it does not extend to arbitrary pytest reports.

[trusted_toy.py](../../src/test_anchoring/execution/trusted_toy.py) first probes both
images, then runs two reference/bug pairs in four fresh containers. It constructs
the actual execution evidence, serializes it through `EvaluationRecord.from_dict`
and calls the existing scorer. A score of 1 requires the exact zero-input failure
and explicit known-toy attribution. Replay compares outcomes and image/source/profile
identities while allowing timing and console-duration differences. Any unresolved
run stops later launches and retains a partial receipt.

```sh
python3 -m src.test_anchoring.execution.trusted_toy
```

This command has no arbitrary source, path, command, image or environment override.
The first authorized demonstration passed on November 6: both reference executions
passed all three cases, and both bug executions passed two cases and failed only
`test_zero`. The existing scorer returned 1 for each pair. Outcomes and per-variant
image/source/profile identities matched across replay; all four execution containers
had different IDs and confirmed cleanup. The complete
[engineering receipt](../../config/sandbox/toy-receipt.json) retains bounded raw
pytest transcripts, content digests, phase reports, actual execution/scoring records,
boundary probes and container identities. No failed toy attempt was discarded or
silently retried. T002 and T006 remain incomplete.

## Work remaining before any untrusted execution

The platform, pinned image, registered lock and fixed trusted probe now exist.
Review current advisories and actual runtime versions before extending the boundary.
Do not weaken shared daemon settings. The coordinated O007 upgrade above
is complete; any further shared
runtime change or separate VM provisioning needs its own scoped owner decision.

The fixed probe verifies the effective resource settings above. Arbitrary-suite
collection, adversarial behavior and report integrity remain unverified.
A suite can forge an in-process pytest report or exit zero without completion;
container isolation alone does not authenticate counts. Missing report integrity
must stay unresolved infrastructure, not become an automatic model zero.
Disable plugin autoload, ignore external pytest configuration and use a fresh
environment for the reference and each defect/mutant. Bound outer log capture and
disable persistent daemon log growth. Kill and verify removal of every descendant
before marking cleanup complete; startup/daemon failures stay infrastructure errors.

The harmless fixed probe is complete. Only after independent review,
run the collection loop, abnormal zero exit, plugin injection, child survival,
state leakage, empty/skipped/malformed/over-limit, resource exhaustion and network
fixtures inside that boundary. Record exact input/image/profile hashes, commands,
limits and outcomes. No host fallback is permitted, including collection. T002
acceptance and T006 remain blocked until these live checks pass.

## Evidence and attribution

`make check` discovers [execution tests](../../tests/execution/test_contract.py)
and [preflight tests](../../tests/execution/test_preflight.py). They verify exact
byte retention, fail-closed behavior, record invariants, synthetic abnormal-exit,
timeout/cleanup and state-leakage observations, and metadata refusals. Attack source
strings remain inert bytes. These tests are neither live adversarial validation,
a development pilot nor research results. Pytest is installed only in the project
image; no third-party runtime source is vendored here. Codex authored this engineering draft;
the linked Docker/runc advisories supply the version findings.

Cross-module fixtures deserialize execution evidence through the actual scoring
record type. Verified timeouts and abnormal suite exits count as zero; missing
cleanup, observer health or outer disposition remain unresolved. This guards the
denominator boundary without executing any generated source.
