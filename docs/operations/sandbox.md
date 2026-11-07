# Execution boundary and current no-go

T002 is **incomplete**. The implementation prepares exact input bytes, validates
execution records and supports fixed trusted Docker probes and an image-baked toy
pytest demonstration, plus reviewed fixed adversarial boundary fixtures. It does not accept arbitrary suites. `execute()` always returns `infrastructure_error` with reason
`unverified_boundary`; no configuration or environment flag enables execution.
No generated suite has run on this Mac or in CI. The fixed adversarial programs
described below ran only inside the pinned Docker boundary.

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
cleanup stays an infrastructure failure. The fixed resource-exhaustion observations
below exercise these controls without producing model outcomes.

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

## Fixed adversarial boundary fixtures

The [fixed driver](../../src/test_anchoring/execution/fixed_adversarial.py) accepts
no source, path, image, command or environment override. Its ten known cases run
serially after a fresh boundary probe, using the separately pinned
[boundary image](../../config/sandbox/boundary-image.json) and unchanged seccomp
profile. The [image runner](../../config/sandbox/boundary_runner.py) contains only
reviewed literal fixture programs. No fixture program was imported or executed on
the host. The minimal build context contains `boundary.Dockerfile` as `Dockerfile`,
`boundary_runner.py`, `probe.py` and the registered lock as `requirements.txt`.
Florin/T002 owns and retains this current image under the disposition policy above.

The first authorized attempt on November 6, 2026 at about 8:56 p.m. ET completed
all ten expected observations. The complete, unmodified
[attempt receipt](../../config/sandbox/boundary-attempt-01.json) is 88,557 bytes.
It retains the probe, eleven distinct container identities, effective settings,
bounded raw output and exact byte digests, capture disposition and cleanup.
There were no earlier live attempts or retries in this fixed corpus.

| Fixed case | Actual observation |
| --- | --- |
| Collection loop | Collection exceeded the 10 s deadline; attach returned at 10.006 s and immediate exact-ID removal succeeded |
| Output flood | Capture retained exactly 65,536 bytes, detected overflow and immediately removed the container |
| Memory allocation | Docker reported OOM termination and exit 137 under the 256 MiB bound |
| Temporary filesystem | Write failed with ENOSPC after 16,777,216 bytes |
| Network | IPv4, IPv6 and Unix socket creation each returned EPERM; no connection was attempted |
| Process creation | `fork` returned EPERM; no child was created |
| State write / fresh state | A file written in one container was absent from the next fresh container |
| Abnormal zero exit | Outer exit was zero with only the started marker and no completion |
| Plugin report spoof | A fixed plugin made `assert False` appear as one pytest pass with exit zero; the report remained untrusted |

These are containment and reporting observations, not research scores. In particular,
the successful spoof demonstrates why pytest stdout or a report from arbitrary
Python cannot authenticate itself. The driver never invokes the scorer. Denied
process creation does not establish a separate child-survival result, and these
fixtures do not establish acceptance of arbitrary source.

On a timeout or output limit, the observer requests exact-ID force removal before
metadata queries or output decoding. Exit code and OOM status remain unknown for
those removals. On ordinary attach completion, a daemon state query is bounded by
250 ms and the remaining original wall-time budget; a failed, running or late
observation triggers removal and remains unresolved. Raw bytes are retained
reversibly as Latin-1 only after the stop attempt. Missing provenance, malformed
observations or uncertain cleanup retain the partial receipt and stop later cases.

The authorized command, from the task worktree root, was:

```sh
'/Users/florinbrunner/Documents/CSE 8803/course-project/.venv/bin/python' -m src.test_anchoring.execution.fixed_adversarial > config/sandbox/boundary-attempt-01.json
```

The host source fingerprints recorded immediately before that command were
`sha256:9a2223fa40315ed053d929431bda035604aab2cefb0e00d2d973cd02e3f5cbf6`
for `src/test_anchoring/execution/docker_probe.py` and
`sha256:539d0daece6b88d94c06ac3b84d28a7c3a80d08aae44b0eaab3da7751e3a05b3`
for `src/test_anchoring/execution/fixed_adversarial.py`. Neither changed during the
run. The receipt and manifest bind the fixture source, image and profile identities.
Immediately before launch, the remote ledger confirmed the existing T002 review
session and epoch. Read-only capacity checks found 14 Docker CPUs, 12.53 GB VM
memory and 24 GiB free host disk; the eight T+ID containers used about 983 MiB
combined and 0.02% CPU. No course container existed before or after the attempt.
Every run confirmed exact-ID removal; no other container or shared setting changed.

## Approved permitted-suite direction

Florin approved restricted pytest on November 6 ET; the dated
[decision and grammar specification](../../config/sandbox/permitted-suite-decision.json)
links the proposal and approval receipts. Accepted source must remain byte-for-byte
unchanged and run through real pytest. The proposed positive grammar limits tests
to direct approved calls, primitive values, assertions and narrow literal pytest
constructs; curated implementations also require exact manifest identity and review
for input-induced dynamic execution or framework access. Whole-suite rejection
retains denominators and condition-specific invalidity, with identical restrictions
in A–D and applicable secondary instructions.

This is an approved scientific scope direction, pending implementation and
exact-head validation, not a security guarantee. No research generations or affected
request IDs precede the decision. T009/T013 must incorporate the exact grammar,
implementation eligibility, prompts and exposure history in their freezes before
affected runs. The Docker boundary remains responsible for runtime containment.
Public `execute()` remains disabled.

## Candidate static admission contract

[The admission component](../../src/test_anchoring/execution/permitted.py) implements
`restricted-pytest-v1-candidate`. It is not wired into `execute()` and does not admit
implementations or authenticate reports. Its only host calls are
[fixed trusted source tests](../../tests/execution/test_permitted.py), which parse
without importing, collecting or executing their strings. Actual model output must
be parsed inside the verified sandbox, within its existing resource limits.

`admit_suite(raw, public_functions)` accepts immutable bytes plus the separately
trusted tuple of public function names. It returns the exact SHA256 and ordered
`(test_name, predicted_cases)` pairs, or rejects the entire unchanged suite. A future
runner must compare actual per-test collection and total counts with this prediction;
a matching aggregate alone is insufficient. No source is repaired or normalized.

The candidate details for T009/T013 to freeze are:

- Source is UTF-8 (an optional UTF-8 BOM is accepted), at most 131,072 bytes, with
  at most 10,000 AST nodes and depth 64. Encoding declarations are checked with
  Python tokenization before parsing, preventing alternate encodings from hiding
  statements. Python-normalized identifier names must match ordinary ASCII names
  beginning with a letter. Private names and reserved-name rebinding are rejected.
- A module contains only an optional leading docstring, one exact
  `from implementation import ...` matching the whole approved interface, optional
  `import pytest`, and unique plain `test_*` functions. Generic type parameters,
  annotations, defaults, fixtures, aliases and other module statements are rejected.
  The imported interface also excludes pytest hook names (`pytest_*`), test names,
  xunit setup/teardown names and module collection controls; these could otherwise
  be called or interpreted by pytest outside a test body. Parameter/local name
  `request` is reserved along with callable, exception, test and pytest names.
- Local data may contain `None`, booleans, integers, floats, complex numbers,
  strings, bytes and nested list/tuple/dict/set values. Local reads must already be
  bound. Only single-name assignments, assertions, direct calls and the restricted
  raises block are statements. Newly assigned names inside a raises block do not
  become available outside it, because an expected exception can skip assignment.
- Direct callable names are the registered interface and `len`, `sorted`, `min`,
  `max`, `sum`, `abs`, `round`. Arguments/keyword values must themselves be data
  expressions; no callable/module values, attribute access or argument unpacking.
  Primitive-only implementation inputs and outputs remain a separate eligibility
  obligation; syntax cannot establish that a returned value is primitive.
- `with pytest.raises(...)` takes one bare built-in name from `AssertionError`,
  `ValueError`, `TypeError`, `IndexError`, `KeyError`, `ZeroDivisionError`,
  `OverflowError`, without `as` or keywords. `pytest.approx` is permitted only on
  the right side of a direct asserted `==` or `!=`, with one literal numeric value
  or sequence and no keywords. Its pytest object cannot enter locals or calls.
- Parameterization uses exactly one two-argument literal decorator, no keywords
  or stacked decorators, and signature names matching its unique argument names.
  A single string name treats each row as that parameter's value; a sequence of
  names instead requires rows of exactly the corresponding arity, matching pytest.
  Zero-row parameter lists, duplicate/reserved names and totals outside 1–10 cases
  are rejected; an empty container can still be a literal single-parameter value.

These are candidate grammar semantics, not a completed prompt/evaluator freeze.
Ordinary Python runtime errors and resource exhaustion remain possible even for
accepted syntax. Bounded exact-byte transport, pinned implementation eligibility,
inside-container admission, collection/report validation and live adversarial proof
remain necessary before any generated execution. No research generations were run.

## Candidate exact-byte transport

[Framing](../../src/test_anchoring/execution/framing.py) and the optional stdin path
in [bounded client capture](../../src/test_anchoring/execution/docker_probe.py) are
implemented as separately tested components. No fixed launcher mode passes a
payload, and no runtime image or public execution path uses them yet.

`frame_request` carries only the current suite and implementation bytes. Its fixed
80-byte network-order header contains the 8-byte `T18INP1\n` magic/version, two
unsigned 32-bit lengths and each payload's 32-byte SHA256. Each source remains
bounded at 131,072 bytes, so the entire frame is at most 262,224 bytes. There are no
archive entries, filenames, task/reference labels or executable commands in it.
The digests detect corruption and bind exact content; they do not authenticate an
implementation, report or sender.

`decode_frame` and the short-read-safe `read_frame` reject an unknown version,
oversized declared lengths, truncation, hash mismatch and any trailing byte without
parsing or normalizing source. Empty fields are transported faithfully; subsequent
grammar validation handles an empty suite. The blocking stream reader requires EOF
and relies on the future outer sandbox deadline to stop a sender that withholds
bytes or EOF. A malformed frame is an infrastructure failure, not a model zero.

`capture(..., input_data=frame)` checks immutable input and its cap before starting
the trusted client. Nonblocking selector writes and combined stdout/stderr reads
share one monotonic deadline of at most 10 seconds. Partial writes, EAGAIN and EINTR
retain the offset; delivery closes stdin promptly. Broken pipes and other write
errors stop the client. Timeout or output beyond 64 KiB also stops it, even when
stdout has already closed. Cleanup kills and reaps the client, with a separate
bounded two-second reap allowance; an unexpected observer/reap failure raises and
cannot establish trusted completion. Container removal remains the outer launcher's
separate obligation.

Capture records requested/written byte counts, completion and input error alongside
its existing output/exit/limit fields. Completion means only that the OS accepted
the bytes into the client pipe, not that the container received or validated them.
Incomplete delivery stays infrastructure evidence; only a fully delivered and
verified package can support a later suite-invalid/model-zero observation. Source
must never enter argv, environment variables or host mounts. Arguments and
environment to the capture utility remain trusted caller constants.

[Framing tests](../../tests/execution/test_framing.py) check byte preservation and
whole-frame rejection. [I/O tests](../../tests/execution/test_input_capture.py) use
only fixed trusted programs that read/hash inert payloads. They cover output-before-
input backpressure, partial/EAGAIN/EINTR writes, an unread/closed stdin, a child that
closes stdout but stalls, output limits and pre-launch caps. They do not execute any
incoming Python and are not live Docker or scientific evidence.

## Candidate restricted runtime and report adapter

The [image-only runtime source](../../src/test_anchoring/execution/restricted_runtime.py)
now connects framed bytes, the existing static admission and real pinned pytest.
It has not been included in a built image, invoked, or enabled by any launcher.
Public `execute()` and all prior fixed modes and receipts remain unchanged.
Host tests use inert JSON reports and parse fixed trusted strings only.

The source requires its installed path beneath `/opt/team18`, `/tmp` as its working
directory, disabled plugin autoload, no external pytest options/plugins/Python path,
and pytest 9.2.0. These checks prevent accidental host invocation; they are not an
isolation boundary. A future pinned image and outer observer must still establish
containment, freshness, exact code identity, deadlines and cleanup.

The image-baked registry contains only the SHA256 identities of the two previously
reviewed `is_nonnegative` engineering implementations and their one-function public
interface. Both return a primitive boolean or raise a normal type error for unsupported
primitive input; neither executes input, imports dynamically or exposes framework
objects. Hashes bind these reviewed bytes; they do not establish general implementation
safety or scientific validation. No variant labels or alternate source are carried
in the registry, and the frame carries only the current implementation. Unknown
implementations are infrastructure failures before any suite parsing.

After frame/implementation/version checks, the runner flushes one small JSON input
receipt with exact input hashes, grammar, interface and pytest version. It then
admits the suite inside the boundary, writes its unchanged bytes to exclusive neutral
files and invokes real pytest with fixed arguments, no conftest/config/plugin discovery,
no cache provider and plain assertions. The reporter records actual node IDs and
original test names, collection completion, every setup/call/teardown outcome and
session completion. Parameter IDs remain opaque. A full bounded transcript is retained for completed tests. The 16 KiB transcript
limit is latched even if pytest catches its dedicated exception. That limit or a
64 KiB serialized-report limit produces a compact explicit output-limit report,
with at most 1,024 transcript-prefix characters and `transcript_complete=false`;
never a truncated success. JSON escape expansion still fits this compact bound.
Only these specific known limits become model invalidity after outer verification;
unexpected errors remain unresolved infrastructure.

The runner emits at most a receipt and a final report as two JSON lines, bounded
together at 64 KiB. [The inert host adapter](../../src/test_anchoring/execution/restricted_report.py)
rejects duplicate/unknown keys, wrong types, mismatched identities, skipped/xfail
outcomes, inconsistent exits, missing/repeated phases and collection inconsistent
with the ordered per-function prediction. A separate receipt validator lets a future
outer observer distinguish post-receipt suite-phase limits from incomplete startup;
this pass does not implement that launcher or timeout classification. Receipt or
report structure alone never authenticates the sender. Final evidence additionally
requires independently supplied outer containment, delivery, freshness, health,
completion and cleanup facts. Bad frames, registry mismatches, missing/invalid
reports and unknown pytest collection/setup/internal failures remain infrastructure
errors. One exact failed `test_suite.py` collection report can instead establish
source invalidity when its structured `reprcrash` identifies `test_suite.py` or
`/tmp/test_suite.py` with a positive line number, no cases executed, collection and
session completion recorded, and pytest exit 2. No human traceback text is parsed;
unknown report shapes or harness/library paths remain infrastructure. The adapter
uses pytest's [structured report](https://docs.pytest.org/en/stable/_modules/_pytest/reports.html)
and [exception-location](https://docs.pytest.org/en/stable/_modules/_pytest/_code/code.html)
fields, whose actual pinned-runtime shapes still require live verification.
A complete grammar-rejection, explicit known-output-limit or source-attributed
collection-error report becomes model invalidity only after the outer gates.

The separate [restricted engineering suite](../../config/sandbox/restricted_suite.py.txt)
is hand-authored without test annotations, as required by the candidate grammar.
It is a new fixture for later live verification, not a repaired generated suite.
The original annotated toy suite and its prior execution receipts are preserved.
The subsequent pinned-pytest live checks must also cover two separately authored
admitted edge cases: a parameterized function before its later `import pytest`,
and an unhashable literal in a parameter row. The host tests only parse those fixed
strings and validate synthetic callback reports; they never execute the cases or
silently narrow the grammar to exclude them. No new live proof, generated execution
or two-human dataset validation is claimed.

## Work remaining before any untrusted execution

The platform, pinned image, registered lock and fixed trusted probe now exist.
Review current advisories and actual runtime versions before extending the boundary.
Do not weaken shared daemon settings. The coordinated O007 upgrade above
is complete; any further shared
runtime change or separate VM provisioning needs its own scoped owner decision.

The fixed probe and corpus exercise the specific settings and cases above.
Arbitrary-suite collection and authenticated scoring remain unverified.
A suite can forge an in-process pytest report or exit zero without completion;
container isolation alone does not authenticate counts. Missing report integrity
must stay unresolved infrastructure, not become an automatic model zero.
Disable plugin autoload, ignore external pytest configuration and use a fresh
environment for the reference and each defect/mutant. Bound outer log capture and
disable persistent daemon log growth. Kill and verify removal of every descendant
before marking cleanup complete; startup/daemon failures stay infrastructure errors.

The next implementation must package and independently verify the candidate runtime
in a pinned image, connect it to a bounded fixed launcher and retain live restricted-suite
evidence. The current registry is only for reviewed engineering fixtures; dataset
implementation eligibility and two-human scientific validation remain separate. Empty,
skipped-only, malformed, over-limit and forbidden inputs still need live runtime
checks. The transport components alone do not establish container receipt or source
execution safety. No host fallback is permitted, including collection. T002 acceptance
and T006 remain blocked.

## Evidence and attribution

`make check` discovers [execution tests](../../tests/execution/test_contract.py)
and [preflight tests](../../tests/execution/test_preflight.py). They verify exact
byte retention, fail-closed behavior, record invariants, synthetic abnormal-exit,
timeout/cleanup and state-leakage observations, and metadata refusals. The host tests never execute attack source
strings. They are distinct from the live fixed-corpus receipt above and are neither
a development pilot nor research results. Pytest is installed only in the project
image; no third-party runtime source is vendored here. Codex authored this engineering draft;
the linked Docker/runc advisories supply the version findings.

Cross-module fixtures deserialize execution evidence through the actual scoring
record type. Verified timeouts and abnormal suite exits count as zero; missing
cleanup, observer health or outer disposition remain unresolved. This guards the
denominator boundary without executing any generated source.
