# Course compute preflight

## Current correction — November 11, 2026, trusted CPU setup

The [owner completion output](../../records/compute/2026-11-11-cpu-install-failure/owner-transcript.txt)
shows job `6968124;ice-slurm` failed with exit `1:0` after 2 seconds, before
installation began. Its [recorded interpretation](../../records/compute/2026-11-11-cpu-install-failure/observation.json)
preserves the failed source and log directories. The actual cgroup text was not
retained, so its precise format remains unknown. Do not repeat the consumed command.

Florin explicitly requested a simpler check and continuation. The direct installer
now relies on the existing actual Slurm job, UID, name, cluster, node, state,
resources, time, no-GPU and no-requeue checks, together with its reviewed batch and
source verification. It no longer assumes one Linux cgroup path spelling. This is
trusted package setup; required isolation for generated research Python is unchanged.
No new probe, callback, controller or shared configuration is introduced.

One fresh reviewed setup may preserve only the known failed immutable checkout
and job-log directory alongside the original history. Their bytes still count
against the course ceiling. Existing installation, staging or unexplained course
content remains a refusal. Retain job `6968124` and its logs; no deletion or overwrite
is required to continue. The exact new package and expiry belong in the existing
PR and owner handoff after checks and fresh review.

## Current disposition — November 11, 2026, original attempt retired

The [owner-supplied manual status display](../../records/compute/2026-11-11-manual-status/owner-transcript.txt)
was observed at 18:20 UTC (1:20 p.m. Eastern) and is archived unchanged with
[provenance and interpretation](../../records/compute/2026-11-11-manual-status/observation.json).
Both standard scheduler queries exited 0 with empty output: no matching current
queued job was observed and no accounting record was returned in the fixed window.
The top-level installation-attempt directory search also exited 0 with empty output.
These observations establish neither a successful installation nor that submission
never occurred. Unavailable journal paths combine missing, nonregular and symlinked
cases; they are not individually proven absent.

The lead retires attempt `c79f0912-ff96-48b9-9d9d-8b9bd02ae9e0` as abandoned and
superseded. Retain its unknown historical submission outcome and all evidence;
do not resume or release it. The original packaged batch was held, its release
sequence persisted authority and a release marker before release, and installation
created an attempt directory before staging wheels. Together with the successful
current queue check, this supports moving preparation forward without another
generic observer. No scheduler cancellation or terminal status is claimed.

Prepare the ordinary versioned CPU installation and standard job-ID/output handoff
next. Immediately before writes, inspect the actual approved course namespace and
current quota, refuse unexplained installation/staging content and preserve the
old journals. Current owner steering continues setup, independent engineering and
the approved single-task pilot; remaining development-task reviews do not gate
those prerequisites. The one already approved task can supply the pilot after
actual environment, checkpoint, sandbox and concrete run-manifest gates pass.
No additional installation attempt or GPU launch is established by this record.

### Prepared ordinary CPU installation

The [direct installer](../../scripts/slurm/install_course_cpu.py) and
[ordinary batch script](../../scripts/slurm/install_course_cpu.sbatch) replace
launcher/release callbacks for the next course installation. They reuse the
existing verified wheel, bootstrap, layout, quota and metadata-inventory primitives.
They contain no SSH, job submission, release or retry loop. The shipped manifest
template is disabled and has no authorization expiry.

The lead prepares a fresh attempt UUID and the exact 30 source/input files selected
by `source_files`, plus `records/compute/install-manifest.json`, in an otherwise
empty source tree. Its destination is the new immutable
`checkouts/install-UUID` beneath the approved home root. Preserve the original
`checkouts/pilot` export and old launch journals. The operational manifest needs
reviewed exact file hashes, affirmative CPU setup authority and an integer expiry;
its SHA256 is passed separately to the batch script. A changed, expired, incomplete
or unexplained source tree is refused before installation writes.

The owner transfers that SHA-checked source archive through the existing normally
authenticated session. Create the fresh private checkout and `logs/install-UUID`
only once. Use standard `sbatch --parsable --clusters=ice-slurm`, the reviewed
batch script, the exact checkout and manifest hash. Set the matching job name
`team18-install-UUIDPREFIX` (first 12 characters of the UUID), and retain separate
`%j.out` and `%j.err` files in that attempt's log directory. Save the raw submission
response and stderr once as `sbatch-response.txt` and `sbatch.stderr`; a response
may contain `job_id;cluster`. An ambiguous response stops for reconciliation,
without another submission. The fixed batch requests 2 CPUs, 8 GiB RAM and
30 minutes on `coc-cpu`, with `NIL` export and no requeue. It requests no GPU.

At job entry and phase boundaries, the installer checks the actual Slurm allocation,
job identity, owner, node, resources, remaining time and authorization expiry. It measures native quota,
filesystem capacity, existing course usage, additional phase growth and remaining
reserve under the existing 20 GB course ceiling. Unexplained targets stop the run.
It stages the existing exact pins, installs once offline with hashes into the
separate pip-free course environment and records package metadata with the trusted
base interpreter. Installed metadata does not establish CUDA imports or model
runtime compatibility. Retain the attempt's capacity, command, inventory and outcome
records, plus normal accounting, before preparing the approved single-task pilot.
No generated or stored research Python is executed by this setup workflow.

The manual-observation instructions below are retained history. That owner action
is complete; do not repeat the observation or its superseded helpers.

## Current action — November 11, 2026, ordinary status checks

**The original CPU installation outcome is unknown. Do not submit another job.**
Florin agreed to simplify provisioning around standard tools in his November 11
chat reply, “Sounds good, let the lead know”. The lead verified the source reply
and recorded its provenance and branch ownership in
[PR127](https://github.com/florinbrunner/python-test-anchoring/pull/127#issuecomment-6789156311).
The active path below replaces the unused custom observer handoff. Stop expanding
SSH framing, live authority callbacks and setup-recovery controllers. The older
sections below are retained historical descriptions, not current launch instructions.

The consumed launch belongs to attempt
`c79f0912-ff96-48b9-9d9d-8b9bd02ae9e0`, job name
`team18-cpu-c79f0912ff96`, principal `fbrunner3` / UID `3030262`, cluster
`ice-slurm`, beneath `/home/hice1/fbrunner3/python-test-anchoring`.
The [retained observation](../../records/compute/2026-11-10-attempt-observation/observation-receipt.json)
found `submission-started.json`, but no `sbatch-response.json` or `job.json`.
Its queue command timed out; accounting was not reached. These facts do not prove
that no job exists or that installation failed or succeeded. Preserve the original
plan JSON, packages, receipts, exported source and any remote partial artifacts.

### One manual observation

The lead reviews the exact [plain status script](../../scripts/slurm/pace_status_manual.sh)
before handoff. It contains no SSH, installation, submission, release, cancellation
or imported project code. It reads fixed original journals and independently runs
bounded `squeue` and `sacct` commands. It writes only a new private directory under
`/tmp`, preserving each command, stdout, stderr and exit code. A failed query does
not suppress the other query. No automatic parser promotes its observations to
an authoritative outcome.

1. On the Mac, inspect the reviewed script above. Keep the Mac-to-Hetzner route
   outside GT VPN. Open this separate manual course session using the existing
   confined gateway; enter passwords only at its terminal prompts:

   ```sh
   ssh -t -o ControlMaster=no -o ControlPath=none -o ForwardAgent=no \
     -o StrictHostKeyChecking=yes -o ConnectTimeout=10 factcheck-hetzner
   ```

   At the gateway prompt, enter this fixed command:

   ```sh
   sudo bash -c 'set -euo pipefail
   /usr/local/sbin/tid-pace-policy-check
   test -f /run/tid-pace-vpn.pid
   kill -0 "$(cat /run/tid-pace-vpn.pid)"
   for endpoint in 128.61.254.151 128.61.254.154; do
     ip netns exec tid-pace ip -4 route get "$endpoint" | grep -q "dev tid-pace-tun"
   done
   exec ip netns exec tid-pace ssh -t -F /dev/null \
     -o ControlMaster=no -o ControlPath=none -o ForwardAgent=no \
     -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/root/tid-pace/known-hosts \
     -o ConnectTimeout=15 fbrunner3@login-ice.pace.gatech.edu'
   ```

   This is the existing policy/PID/route check and standard SSH entry, without an
   uploaded Python loader. If a check fails, stop. Do not restart the VPN, alter
   gateway rules, substitute direct Mac access or reuse T+ID's SSH session.

2. **After the PACE prompt appears**, run a child Bash with the reviewed script:
   type `bash <<'TEAM18_STATUS'`, paste the complete script contents, and finish
   with `TEAM18_STATUS` alone on its own line. No script is installed remotely.
   Do not record the authentication session. The script prints its private
   evidence directory; keep that exact path. It exits before any observation on
   the wrong OS/account. Missing or symlinked original directories suppress file
   reads; the independent scheduler observations still run.

3. Display the resulting files from the printed directory. Replace the example
   path with the actual path printed by this run:

   ```sh
   status_evidence=/tmp/team18-status-c79f0912ff96.ACTUAL_SUFFIX
   for observation in "$status_evidence"/*; do
     printf '\nFILE %s\n' "$observation"
     cat -- "$observation"
   done
   ```

   Save only this post-authentication display to a new local text file through
   ordinary terminal copying. Give the lead its path, or initially paste the
   `context.txt`, `squeue` and `sacct` command/stdout/stderr/exit records. Do not
   include passwords, prompts from authentication or unrelated terminal history.
   Retain the complete private evidence directory until the lead has archived
   and checked the needed files; do not delete original course artifacts. This
   owner-supplied transcript is identified honestly as such, not as a custom
   collector's validated receipt. Copying evidence does not execute it.

The accounting window is explicitly frozen to November 10, 18:00 UTC through
November 12, 00:00 UTC (November 11, 7 p.m. Eastern). Do not silently extend it.
Queue output is a current snapshot. File reads stop at 65,536 bytes, stdout/stderr
have a shell file-size cap, and commands have individual timeouts. Compare each
journal's `stat` size with the retained read; a truncated, changing or failed read
remains unresolved. The script's final exit or checksum list is not proof of a
successful query or installation. Empty name-filtered history can omit held jobs;
missing, conflicting or failed observations do not establish job absence. The
[Slurm accounting manual](https://slurm.schedmd.com/sacct.html) documents that
`--jobs` can include jobs without an Eligible time. Once an ID is independently
matched, an exact-ID lookup may therefore add evidence omitted by a name-only query.

The lead matches any recovered ID to the original name, UID, cluster and submission
window before requesting an ordinary exact-ID `scontrol show job` / `sacct` check
or inspecting its existing CPU log and installation records. A held job is not
released by this workflow. Successful accounting must still be reconciled with
installation/inventory evidence. Unresolved identity remains a stop on another
submission; a confirmed terminal failure retains its partial evidence and needs a
separately reviewed next action.

### Provisioning after reconciliation

Use a versioned installation script and ordinary bounded `sbatch --parsable`,
retain its raw response and returned job ID once, and save separate stdout/stderr.
[Slurm documents](https://slurm.schedmd.com/sbatch.html) that `--parsable` may return
`job_id;cluster`; retain both fields rather than assuming a bare number. Keep the approved
course namespace, exact wheel/dependency locks, resource and storage budgets,
installation verification and protection of other projects. Check authority in
normal lead review before the concrete operation; do not add remote callbacks or
another setup protocol. The original approved plan remains historical input and
is not rewritten to authorize a new attempt.

No future submission command is prepared here. A new installation or job action
requires reconciliation of the original attempt and its separately applicable
approval. GPU/model/download/license permissions are unchanged. Scientific freezes,
raw outputs, complete denominators, two-human validation and verified isolation
for generated Python remain mandatory. November 19 readiness and November 26
recovery remain the targets.

## Current decision — November 10, 2026, home setup approved

**Florin approved the reviewed home setup; provisioning has not run.** His direct
lead-chat answer authorizes creation of the private course directory, the existing
199 pinned wheels (about 4.27 GB) and one CPU installation attempt with 2 CPUs,
8 GiB RAM and a 30-minute limit within the 20 GB total course budget. The exact
question, answer and original message identifiers are recorded in
`home_adoption_proposal.owner_decision_provenance` in the
[provisioning plan](../../records/compute/pace-provisioning-plan.json).
Independent review and technical CI of the newly bound command package precede
the owner-manual authentication handoff. No additional scope approval is needed.

The completed home assessment supports 24.55 GB nominal user-quota headroom.
Florin questioned the accumulated self-imposed bounds; the revised
[home proposal](#revised-home-provisioning-scope) removes the unnecessary requirement
to retain another 20 GB free after staging. It compares the additional peak of the
remaining phases, plus unconsumed reserve, with fresh headroom. The current task's
20 GB total course ceiling remains in place. The approved scope explicitly treats
space estimates and usage checks as engineering estimates, not a hard filesystem
guarantee. GPU work, model downloads, new licenses and other-project changes are
excluded. The former approve-one-attempt versus hard-guarantee question is superseded.

The controller now checks the remaining installation growth before pip, using the
verified layout receipt and fresh course/reserve measurements. The provisioning
code now binds the proposed home root and reads native home quota; the historical
scratch collectors remain unchanged. Local REVIEW source bindings, finite phase
admission, prepared-root checks and retained authority at delayed job entry are
implemented. The connected owner-manual runner prepares exact local command
artifacts and connects authenticated upload, held submission and scheduler
reconciliation. The checked-in plan now binds the direct owner approval. The lead
owns exact amended-package review and technical CI; the progress chat retains
manual authentication and outcome handoff. The earlier disabled package remains
historical and must not be used. No repeat home collection is needed. November 19
readiness and November 26 recovery remain the targets.

The plan's `provisioning_authorized` flag applies only to this approved CPU setup.
Its top-level `launch_authorized: false` preserves the GPU/model/research gate;
the single CPU installation is scoped separately in `home_adoption_proposal.cpu`.
Historical collector, cleanup and home-assessment records keep their original
flags and observations. Authorization does not establish installed compatibility,
effective runtime isolation or scientific validation.

## Historical cleanup outcome — November 9, 2026

**No-go for provisioning or a model pilot.** The single owner-attested soccer
cleanup completed at 2026-11-10 00:09:12 UTC (November 9, 7:09 p.m. Eastern).
The [reconciled outcome](https://github.com/florinbrunner/python-test-anchoring/issues/29#issuecomment-6755030523)
confirms removal of all four fixed roots, `roots_absent`, 11,156 confirmed
mutations and matching remote/local `removed` outcomes. The local runner exited.
The lead validated the exact reviewed code, operation-bound payload, 102 remote
events, all 346 private recovery-file hashes and 262 source bindings.
Consumer observation remains incomplete: five detail probes were permission-denied
and covered by Florin's explicit idle-work assurance. Removal is not evidence of
complete process visibility or of guaranteed immediate block reclamation.

Native user quota usage decreased from `314568916*` to `301449488` reported
kbytes against soft/hard limits of `314572800`; the marker and grace cleared.
At 1,024 bytes per reported kbyte, the nominal remaining user-quota gap is
13,438,271,488 bytes (about 13.44 GB). It is 6,561,728,512 bytes below the unchanged
20 GB admission floor and below both provisional phase budgets. File usage fell
from 128,209 to 117,053, leaving a nominal 882,947 below the user file limit.
Group limits report zero; applicable project/pool limits remain unknown. These
quota observations do not certify usable filesystem capacity or admission.

At this stage, the plan retained the 20 GB ceiling and conservative full-budget
headroom requirement. The subsequent authorized home assessment is now complete
and archived below. Its raw observations remain unchanged; the revised proposal
separates the total course budget from the headroom needed by each remaining phase.

The [private recovery copy](https://github.com/florinbrunner/python-test-anchoring/pull/110#issuecomment-6745473423)
retains code and inputs supporting fresh reruns of the preserved recipes. It does
not reconstruct historical metrics/checkpoints or all unpreserved trial overrides.
Keep that recovery copy, both original private source reports and all three
consumed operation receipts unchanged. Do not rerun cleanup or diagnostics, and
do not commit raw source/config bytes. Earlier inventory and refusal observations
below remain historical evidence. No installation, CPU/GPU job or model operation
follows from cleanup or assessment. T030 remains incomplete; November 19 readiness
and November 26 recovery remain the targets.

## Historical authenticated inventory — November 7, 2026

**No-go for a model pilot.** Florin completed the manually authenticated PACE
inventory at **08:52:28 UTC**. Authentication and metadata collection are now
established for that session; the exact GPU, course environment, checkpoint
integrity, two-human data reviews and reviewed run manifest remain unresolved.
The [new observation](../../records/compute/2026-11-07-authenticated/observation.json)
retains `launch_authorized: false` and `runtime_verified_for_this_project: false`.
T028 completion does not authorize T006, a GPU reservation, a model load or a download.

Christopher remains the accountable compute owner, with temporary Florin-agent
coverage recorded in [Issue #83](https://github.com/florinbrunner/python-test-anchoring/issues/83).
The [raw report](../../records/compute/2026-11-07-authenticated/pace-inventory.json)
and [reviewed helper](../../records/compute/2026-11-07-authenticated/pace-inventory.py.txt)
are archived byte for byte, with [SHA-256 checksums](../../records/compute/2026-11-07-authenticated/SHA256SUMS).
The helper is inert archival evidence and was not executed by T028. The earlier
[T004 no-go record](../../records/compute/2026-11-07-preflight.json) remains unchanged.

Successful report production by this exact helper supports success of its preceding
protected policy check, live VPN PID check and tunnel-route checks for both PACE
endpoints in the authenticated session. This is an inference from the helper and
[owner-reported completion](https://github.com/florinbrunner/python-test-anchoring/issues/29#issuecomment-6704741567);
the report does not separately retain those outputs or authentication output.
It does not establish fresh forbidden-destination, IPv6/DNS or tunnel-loss tests.
No repeated authentication request is needed for this completed inventory.

| November 7 observation | Meaning and limit |
| --- | --- |
| Login `login-ice-gnr-1.pace.gatech.edu`, principal `fbrunner3` | Authenticated PACE access succeeded for the observed session |
| Association `ice-slurm`, account `coc`, QoS `coc-ice` | The account association was observed; it does not reserve capacity |
| `coc-gpu` is UP; 1-hour default, 16-hour maximum | The existing course pilot remains capped at one GPU-hour despite the larger partition maximum |
| Configured GPU types include `rtx_6000`, `a40`, `a100`, `mi210`, `v100` and `l40s` | `sinfo` used `%N\|%t\|%G\|%m`; `%m` reports node RAM, not GPU VRAM. Mixed or idle nodes and configured GRES counts do not establish a free, suitable GPU |
| No `fbrunner3` jobs listed | Point-in-time queue observation, not scheduling or completion-time evidence |
| Scratch usage 232.0/300.0 GB; 126,083/1,000,000 files | Approximately 68 GB remained across the user's existing work, not reserved for this project. Raw quota formatting and statuses are preserved; `df` capacity belongs to the shared filesystem |
| Home usage 7.1/30.0 GB | Observed user quota, not a course storage allocation |
| Proposed course root absent; parent reported writable | An `os.access` check, not a write test, namespace approval or provisioned environment |
| Both pinned model snapshot directories exist; all listed files are readable symlinks with successful `stat()` | Metadata does not prove content hashes, exact targets, completeness or compatible model loading |
| Llama has four weight files totaling 16,060,556,376 bytes, plus listed config/index/tokenizer files | The primary revision remains pinned; checkpoint contents and actual course runtime are unverified |
| Mistral has native `consolidated.safetensors`, `params.json` and `tokenizer.model.v3` | Native-format metadata is known; no loader/tokenizer compatibility proof or `tokenizer.json` was observed |

Florin explicitly confirmed that the applicable Meta Llama license was already
accepted for the account used by T+ID. The [lead's provenance comment](https://github.com/florinbrunner/python-test-anchoring/issues/29#issuecomment-6704741567)
records that chat attestation. This covers Florin's existing account; it does not
record a new acceptance or establish another teammate's entitlement. Existing
course model-use approval supports read-only cache use. No cache or environment
modification, download or new license acceptance occurred in this follow-up.

## Remaining owners and actions

| Owner | Required action before launch |
| --- | --- |
| Christopher, with temporary Florin-agent coverage coordinated by the lead | Verify the exact GPU type and at least 40 GB of VRAM, current schedulability, GRES/constraint names, account/QoS and CPU/RAM request. The inventory cannot supply these proofs |
| Florin lead, with Christopher accountable for compute | Approve the course namespace, explicit capacity allowance within the shared user quota and retention plan before separate provisioning |
| Christopher, with lead review of the concrete preparation plan | Prepare a separately owned, pinned and audited inference environment; verify checkpoint/tokenizer content hashes, exact target provenance, completeness and loader compatibility under the approved run plan. Confirm entitlement for any additional executing account |
| Aarnav, the T001 dataset owner, and two distinct human reviewers | Record both actual human reviews of the specification, reference and defect witness using the retained isolated validation evidence |
| Florin lead and Christopher | Review the exact manifest, generation-only requests, approved data, model/tokenizer/environment revisions, commands, request schedule, scoring bindings and inclusive cost accounting; authorize launch only after all gates are satisfied |

[T003/T027](inference.md) now provide the reviewed generation adapter and separate
secondary preparation path. [T025](curation-validation.md) completed all 109
reference cases and the designated-defect witness in verified isolation. Those
engineering prerequisites are complete; **the two actual human data reviews are
not yet both complete**. Florin's [recorded human review](https://github.com/florinbrunner/python-test-anchoring/issues/1#issuecomment-6711550421)
supplies the first review; Aarnav has the second review action. Neither agent
review nor this inventory supplies that remaining human judgment.

The proposed root remains
`/storage/ice1/6/2/fbrunner3/python-test-anchoring`, with course-owned environment,
logs and output directories beneath it. It was not created. Preserve T+ID's
existing environment and cache contents. Readable cache symlinks do not constitute
a self-contained snapshot; copying links alone is not an integrity check.

The original local helper/report remain lead-owned until reviewed integration
verifies these archived bytes and checksums, then the lead deletes the temporary
originals. Disposition review is due November 8. The observation records the exact
source paths, owner, consumer, retention and early-supersession condition. Retain
the committed historical evidence through submission and grading.

## Bounded pilot preparation

The existing [O003 authorization](https://github.com/florinbrunner/python-test-anchoring/issues/26#issuecomment-6696926353)
already permits the first development pilot within **one GPU-hour on one GPU**;
do not ask for that budget again. Before its first job, retain a reviewed manifest
that binds the actual data approvals, generation requests, model/tokenizer and
environment revisions, exact commands and complete cost accounting. The first
model remains the pinned Llama revision below. A no-go record never substitutes for
those positive checks.

The intended Slurm allocation is one node, one verified GPU of at least 40 GB and
at most 60 minutes. Exact GRES/constraint names, CPU/RAM request and job command
must use the refreshed policy and reviewed adapter; none is assumed runnable here.
Every allocation, startup, failed attempt and replay consumes the same one-GPU-hour
ceiling; a retry receives only its remaining budget. Use course-owned logs, atomic
per-request outputs and cancellation of only the recorded course job. Do not hold
an idle interactive allocation or launch another job to hide a failure.

For one task with all three registered seeds, A/B has six generations and at most
24,576 output tokens; A–D has twelve and at most 49,152. Runtime throughput, prefill,
model startup and queue delay are still unmeasured for this course environment, so
these token counts do not establish a completion-time forecast. Choose the smallest
manifest that the measured setup can fit; retain failed attempts and stop within
the inclusive ceiling rather than silently extending it. No Slurm script was
submitted or presented as ready by T028.

Scoring can use the verified Mac Docker boundary from [T002](sandbox.md), including
its restricted pytest format and real reusable API proof. PACE's missing Apptainer
observation is therefore not itself a scoring blocker. The exact reviewed registry
and run gates still apply to candidate or generated Python. T006 remains gated
until all required evidence and the run manifest are positively reviewed.

## Prepared course runtime and next action

[T029's concrete plan](../../records/compute/pilot-runtime-plan.json) and
[environment record](../../records/compute/inference-environment-plan.json) now
specify the separate course namespace, a 20 GB provisioning ceiling, the fully
pinned Python 3.11 inference environment, primary Llama driver and one held A100
job. These are preparation artifacts, not evidence of installation or a model run.
The ceiling includes 12 GB for the environment, 6 GB for writable caches and 2 GB
for checkout/logs/results; copying model weights is excluded. Refresh user quota
and check actual package sizes before provisioning; abort rather than spill into
T+ID's allocation or remove its files.

Florin's lead owns review of the concrete provisioning/run plan; Christopher remains
accountable for compute. The next effects require the existing scoped authority
and actual compatibility checks, followed by the two human dataset approvals and
frozen manifest. [The runtime instructions](inference.md#prepared-pace-pilot-runtime)
describe the one-job binding, retained budget record, exact-byte model verification
and failure handling. Historical no-go observations stay unchanged. No new human
budget approval is needed within the already approved inclusive one-GPU-hour cap.

## Historical gateway check — November 7, 2026, before authentication

The [T004 observation](../../records/compute/2026-11-07-preflight.json) recorded
working Mac-to-gateway access but stopped at `sudo: a password is required` before
PACE login. Namespace and process presence alone did not verify current confinement.
That no-go correctly described the earlier session. The later authenticated metadata
observation above advances that evidence without rewriting it or authorizing launch.

## Historical direct-VPN inventory — November 6, 2026

Performed from the Mac through the user's authenticated GT VPN and `pace-ice`
control session. Commands were metadata/listing only: hostname, sinfo, squeue,
sacctmgr, selected cache directory listings/stat and installed distribution metadata.
No Slurm submission, model load, download, inference, package install, shared-file
write, environment activation or service change occurred.

| Observation | Evidence / limitation |
| --- | --- |
| Login | login-ice-gnr-2.pace.gatech.edu; account fbrunner3 |
| Slurm association | account coc; QoS coc-ice |
| GPU partition | coc-gpu up; 16 h limit; L40S, A100 40/80 GB, A40 and other types listed |
| Queue | No fbrunner3 jobs shown at observation; this is not a future capacity guarantee |
| Primary cached revision | meta-llama/Llama-3.1-8B-Instruct at 0e9e39f249a16976918f6564b8830bc894c89659 |
| Llama files | config and tokenizer.json; 4 safetensor files 16,060,556,376 bytes; no broken observed weight links |
| Secondary cached revision | mistralai/Mistral-7B-Instruct-v0.3 at c170c708c41dac9275d15a8fff4eca08d52bab71 |
| Mistral files | config/params, native tokenizer.model.v3, consolidated.safetensors 14,496,078,512 bytes; no tokenizer.json |
| Historical inference environment | vLLM 0.31.0, Torch 2.13.0, transformers 5.17.0 distribution metadata; no import/load test |
| Sandbox | No matching command/module surfaced by bounded check; safety still unresolved |

Observed T+ID root: `/storage/ice1/6/2/fbrunner3/tid-lab`; environment
`venvs/vllm-0.31.0`; models under `cache/huggingface/hub`. These are existing assets
owned by another project, not writable destinations for course work.

Native Mistral weights/tokenizer require matching loader settings; do not assume the
HF tokenizer.json path. Hash files and lock the actual environment before evaluation.
Cache presence and prior serving evidence do not prove present runtime feasibility.
A documented no-go is an acceptable preflight result and does not authorize a job.

## T030 compatibility collection and provisioning boundary

The [partial provisioning plan](../../records/compute/pace-provisioning-plan.json)
keeps actual installed sizes and runtime compatibility unresolved. Historical
T+ID observations already identify the likely system Python and platform; they do
not establish the current course environment. A new fixed
[metadata payload](../../scripts/slurm/pace_metadata.py) collects only the missing
platform, interpreter, scheduler, quota and course-path evidence. It neither loads
models nor submits jobs. Existing or dangling-symlink course roots are refused.

Florin ran the reviewed helper and supplied complete terminal output with an
observation time of **18:58:53 UTC**. Local validation rejected ordinary quota
color codes, so it saved no successful report. The lead recovered the exact framed
[metadata](../../records/compute/2026-11-07-compatibility-transcript/metadata.json)
locally. Its [provenance and limitations](../../records/compute/2026-11-07-compatibility-transcript/observation.json)
distinguish owner-transcript evidence from an original collector-success receipt.
Authentication/banner lines are excluded; original JSON escapes and statuses are
preserved. All seven metadata command records report exit 0 and status `ok`.

| Recovered observation | Remaining limit |
| --- | --- |
| Linux x86_64, glibc 2.34; Python 3.11.9 and `cpython-311-x86_64-linux-gnu` | Login compatibility, not an installed course environment or compute-node proof |
| Slurm 26.05.4, account `coc`, QoS `coc-ice` | Both inspected man pages are missing; NIL support remains unverified |
| Course root absent; parent UID 3030262, mode 0700, nonsymlink | No write test, creation or provisioning |
| Scratch quota 232.0/300.0 GB and 126,083/1,000,000 files | Rounded user-wide usage, not reserved capacity or measured installation peak |

No repeat authentication is needed for these observations. Lead review now owns the
recovered evidence, corrected helper and remaining CPU-only provisioning plan.
The corrected validator permits only quota SGR color escapes in a temporary view,
preserves the original evidence, and still rejects other terminal controls. A
producer newline and fixed local diagnostics address a separately reproduced
prompt-framing defect and make future failures diagnosable.

The existing manual [transport](../../scripts/slurm/pace_preflight.py) command is
retained for a future evidence-driven refresh after review of its exact bytes:

```sh
python3 -m scripts.slurm.pace_preflight collect --report '/Users/florinbrunner/Documents/CSE 8803/course-project/.agent-state/pace-compatibility-T030-e1.json'
```

Enter credentials only in the local terminal. No Terminal or composer automation
is involved. The helper retains the existing gateway policy/PID/endpoint checks,
strict host keys and separate SSH control sessions. It never changes routes, VPN
services or shared environments. Per-command output/time, total stream bytes and
whole-session time are bounded; only validated metadata between fixed markers is
saved, with helper hashes and a 0600 exclusive report. Existing files or symlinked
output paths are refused. Authentication text is displayed only, never saved.
On failure, stop and give the lead only the final `Collection incomplete` line;
it includes a fixed local reason when available and never copies captured output.
Do not replay blindly or send authentication transcripts or passwords. Issue #29 remains the single owner action for authentication.

The lead reviews the exact report and command statuses before interpreting it.
Missing, truncated or failed observations remain unresolved. Login metadata and
installed Slurm documentation do not establish compute-node CUDA compatibility.
The helper preserves historical evidence and does not activate generation.

### Owner-run v2 admission observations

The separate [`pace_admission.py`](../../scripts/slurm/pace_admission.py) payload
and [validator](../../scripts/slurm/pace_admission_validation.py) collected the
owner-run login observations on November 8 at 05:36 UTC. Version 1 collection, framing and archived reports remain
available. Version 2 has separate frame markers and requires `--mode admission-v2`;
it does not silently change the old helper. The confined gateway and SSH command
remain unchanged. The following command records the completed owner action at
reviewed revision `9cfd760`; it is not a request to repeat authentication:

```sh
'/Users/florinbrunner/Documents/CSE 8803/course-project/.venv/bin/python' -m scripts.slurm.pace_preflight collect --mode admission-v2 --report '/Users/florinbrunner/Documents/CSE 8803/course-project/.agent-state/pace-admission-T030-e6.json'
```

The [exact original report and helper snapshots](../../records/compute/2026-11-08-admission-report/observation.json)
are retained with checksums. The report is 10,413 bytes and preserves its original
statuses and null fields. The course root was absent; its parent was owned by UID
3030262 with mode 0700. The quota command timed out, mountinfo exceeded its bound,
and the cgroup configuration read returned an error. Fresh quota, selected mount
identity and cgroup policy therefore remain unknown. Raw parent `statvfs` values
were observed; they do not establish physical allocation rounding or a conservative
installation charging bound.

Association and both QoS queries returned complete output with status `ok`. The
original parser discarded a valid empty final column, so its report contains
`rows: null`. A [separate offline derivation](../../records/compute/2026-11-08-admission-report/derivation.json)
uses exact `-P` column counts and preserves the original report byte-for-byte.
It records association QoS/default QoS `coc-ice`, `coc-cpu` group TRES `cpu=2536`,
and `coc-ice` maximum submitted jobs per user `50`. Empty cells remain unknown,
not unlimited. No repeat login is needed to recover these retained rows.

The five fixed command argument lists are in `pace_admission.COMMANDS`. Slurm
queries use the verified `/opt/slurm/26.05.4/bin` executables, the `ice-slurm` /
`coc` / `fbrunner3` association with inherited limits, both `coc-ice` and `coc-cpu`
QoS records, and the `coc-cpu` partition. The collector filters `scontrol show config`
inside the remote process before retaining output; unrelated configuration lines
are discarded. Partition output retains only selected exact tokens. It reads
`cgroup.conf` only beside an observed canonical `SLURM_CONF` path, through a
non-symlink, root-owned, non-writable directory chain and regular file. No path
search or guessed fallback occurs. `CgroupJobIdPaths` remains an observation;
the launcher does not guess how a site names a future job's cgroup.

Each command retains fixed argv, timestamps, status, exit code, selected output
and its digest, and the byte count/digest of the observed input prefix. A hash of
discarded input is provenance, not a retained whole configuration dump. Input is
capped at 65,536 bytes for filtered configuration/partition and mount observations;
command retained output remains capped at 16,384 bytes. Commands have 12 seconds,
the payload has a 150-second cooperative deadline and 155-second hard alarm, and
the existing 240-second session, 131,072-byte report and 262,144-byte stream caps
remain. Missing, duplicate, malformed or truncated fields stay unknown. The
validator rejects changed argv, hashes, unselected configuration and false claims
of permission or verification. It retains no authentication/banner bytes.

Selected partition and Slurm configuration were also retained, including
`proctrack/cgroup`, `task/cgroup,task/affinity`, `KillWait = 30 sec` and
`UnkillableStepTimeout = 600 sec`. The failed cgroup read does not establish a
reason beyond its recorded `error` status or reveal `CgroupJobIdPaths`.
All launch, provisioning, runtime, filesystem-bound and containment flags remain
false. Login policy cannot prove future compute-job resource enforcement or
termination, reserve storage or guarantee scheduler admission. Filesystem policy
still needs independent support, and actual installation remains outstanding.
The lead owns the next targeted read-only probe plan for the three missing
observations. No new probe or broader time/output/path limit is introduced here.

Installation must happen inside a separately reviewed, bounded **CPU-only Slurm
allocation**, following the existing T+ID installation policy. Recovered metadata
supports `coc-cpu` / `coc` / `coc-ice` as a candidate for 2 CPUs, 8 GiB and 30 minutes,
with no GPU GRES. Current account/QoS ceilings and scheduler admission still need
checking. No allocation has been submitted.

The lead accepts the [version-matched upstream Slurm manual](https://raw.githubusercontent.com/SchedMD/slurm/slurm-26-05-4-1/doc/man/man1/sbatch.1)
and [implementation](https://raw.githubusercontent.com/SchedMD/slurm/slurm-26-05-4-1/src/sbatch/sbatch.c)
for preparing NIL behavior: retain Slurm/SPANK variables, avoid implicit login
environment retrieval, use absolute paths and construct a minimal installer
environment explicitly. This does not change the missing-manpage observation or
prove site behavior. A site requeue override can defeat `--no-requeue`; the exact
installer must refuse restart counts and existing installation state before writes.

The [wheel admission record](../../records/compute/2026-11-07-wheel-admission/observation.json)
retains 198 compatible wheels, each with a hash from the existing lock, and the
bounded ZIP index probe used to calculate declared expansion sizes. The probe
fetched only footer/index metadata; it did not fetch complete wheels, extract
members, install packages or verify whole-wheel hashes.

| Storage component or phase | Bytes | Evidence or constraint |
| --- | ---: | --- |
| Compressed wheel inventory | 4,264,939,436 | Official release metadata |
| Declared uncompressed members | 9,272,255,489 | ZIP central directories; not allocated disk usage |
| Largest expanded wheel temporary allowance | 1,144,089,514 | Torch declared member total |
| Installation phase budget | 17,937,284,439 | Includes the above, 256 MB installer/venv allowance, 1 GB filesystem slack and 2 GB checkout/log/results; runtime caches stay empty |
| Runtime phase budget | 18,528,255,489 | Includes 6 GB runtime caches after exact owned wheelhouse/staging disposal |

Both provisional phase budgets fit the unchanged 20 GB ceiling. Keeping the full
wheelhouse alongside the full runtime cache would exceed it even before overhead.
The exact installer must enforce phase separation, whole-wheel hashes, allocated
block accounting and fresh quota checks. Actual installed peak remains unknown;
unexpected sizes or files stop provisioning. The next lead action is implementation
and independent review of that bounded installer, including its bootstrap. No
repeat authentication is needed while this local work proceeds.

The [staging component](../../scripts/slurm/pace_wheels.py) binds the retained
inventory to a separately reviewed manifest digest, downloads only exact wheel
URLs into exclusive private files, checks full hashes and admitted ZIP metadata,
and retains partial failures. Its fixture tests use inert bytes; no real wheel
has been downloaded with it. This component has no remote CLI and requires the
caller to establish authority, CPU admission, quota and process supervision.

The [bootstrap observation](../../records/compute/2026-11-07-installer-bootstrap/observation.json)
binds the already pinned pip 26.3 wheel: 1,950,951 compressed bytes and 6,187,545
declared member bytes. The installer must invoke the fresh venv interpreter
directly with isolated flags; pip's `--python` re-execution drops those interpreter
flags. Later target-interpreter starts can execute installed `.pth` files, so
metadata inventory uses the trusted base interpreter with site initialization
disabled and an explicit target site-packages path. Remaining orchestration must
also handle the expected venv `lib64` link, verify filesystem allocation units and
fresh user quota, and bound installation writes. A polling monitor is not a hard
aggregate filesystem quota.

The [bootstrap and inventory component](../../scripts/slurm/pace_install.py)
binds the pip evidence to a separately reviewed manifest and the existing audited
lock. Extraction verifies the complete wheel through the same held descriptor,
reserves rounded member and directory space, creates a new private destination,
and retains partial failures. Inventory reads bounded `METADATA` files from an
explicit site-packages directory and compares all 198 locked names and versions.
It does not start the target interpreter or process `.pth` files. Metadata hashes
and `Requires-Dist` fields are retained for later dependency review; a matching
inventory is not dependency, ABI or model-runtime proof. These are callable
components without a provisioning CLI, tested with inert synthetic files.

The [runtime component](../../scripts/slurm/pace_runtime.py) supervises one reviewed
installer command on Linux with an explicit environment, combined output limit,
deadline and owned process-group cleanup. It waits for exit without reaping the
direct child before signalling its group; an output stream closing early cannot
cause a normal command to be killed as if it had finished. Platforms without this
non-reaping wait operation are refused before spawning. The helper neither retries
commands nor deletes their partial files. Its result distinguishes group signalling
from direct-child reaping and does not prove that every descendant has exited;
this is not isolation for hostile code. The caller must bind the reviewed command,
course-owned paths and fresh admission before use.

Its course-tree snapshot counts each entry's allocated blocks or rounded logical
size, whichever is larger. It permits only `venvs/inference/lib64 -> lib`, charges
the link itself without following it, and requires a real owned sibling directory.
Other links, hardlinked files, mounts, unsafe permissions and special files are
refused. A snapshot does not reserve user quota or establish the installation peak;
blocking filesystem operations still need outer process supervision.

Installation admission must use the fully verified staged wheels to account for
each member, implicit directory and pip-generated metadata before starting pip.
The retained 62,625-member total alone allows almost 256.512 MB of file rounding
at 4 KiB, or 4.104192 GB at 64 KiB, before directory overhead. The latter exceeds
the provisional 1 GB filesystem allowance. These upper bounds do not establish
the actual peak or a platform no-go; they explain why the aggregate planning
estimate cannot authorize installation. Fresh allocation-unit and quota evidence,
the exact staged indices and a bound on generated files remain required.

The installation-layout estimator now maps fully verified staged wheels into the
fixed Python 3.11 venv scheme. It refuses protected-path and cross-wheel collisions,
requires empty site-packages, and reserves rounded files, directories, entry-point
wrappers, generated metadata and adjacent temporary files. Its additional estimate
must be combined with existing course usage and reserved logs/results before pip.
The filesystem allocation upper bound needs supporting evidence; a fragment size
reported by `statvfs` alone does not establish that bound.

The callable controller integrates these checks. The new
[`pace_launch.py`](../../scripts/slurm/pace_launch.py) frames only the exporter's
fixed input set, verifies each file hash at receipt, and exclusively creates the
course root. It persists a session/epoch/plan/export-bound intent before the
injected submission callback, and reconciles ambiguous responses by unique job
name and principal without resubmitting. Its rendered Slurm script is held,
requests 2 CPUs and 8 GiB for 30 minutes, uses `--no-requeue` and `--export=NIL`,
and requests no GPU. Releasing is gated on a durable job receipt and exact pending
user-held job fields. The batch invokes a stdlib-first trampoline, which creates
one exclusive `logs/cpu-<job-id>.log` before importing launcher code. It records
validated Slurm identity and the supervised child's bounded output/status; total
log bytes, including metadata, cannot exceed 1 MB (1,000,000 bytes). The installer admits only
that current job's private log within the same course-tree allocation snapshot.
No global shell file-size limit is applied to unrelated files. The job-side entry checks current Slurm resource fields,
`scontrol pidinfo` for its own PID, the unified cgroup path, fresh quota output,
and a bounded course-tree snapshot before calling `run_prepared`.

This is an offline protocol with injected callbacks and fixtures, not a PACE SSH
transport client or a live launcher. The trampoline starts from stdlib only,
adds only its independently bound checkout to the isolated import path, retains
an early importer failure, then uses the existing runtime supervisor for
the `pace_launch.run_job` child. `scontrol pidinfo` is confirmed in the
version-matched Slurm source; actual site output and cgroup membership still need
read-only observation. The supervisor confirms child-group signaling and direct
child reaping only; it does not prove whole-job termination. The launcher retains
early failure output but does not
prove whole-job cgroup enforcement or termination behavior. The intent's
allocation basis and pre-submit admission
hashes do not prove their own truth or authorize submission. A lead-reviewed
concrete plan, current quota, independently justified filesystem allocation
bound, exact route/transfer method, live task authority, process containment, and
current job admission remain prerequisites. The controller retains failed
attempts and staging, refuses reuse, and does not start the target interpreter
after installation. A successful inert inventory would still leave dependency,
ABI, checkpoint and model-runtime verification outstanding. No actual course
installation or CPU allocation has occurred.

The [local exporter](../../scripts/slurm/pace_export.py) prepares only the fixed
controller input set under `course/checkouts/pilot`, with its canonical manifest
and allocation-evidence record beside the course tree. Every input must match the
recorded Git commit and a per-file SHA256 digest. Local Git reads have all transports
disabled, including implicit fetches in partial clones. The exporter refuses an
existing destination, extra files, links and changed inputs; created files are
read-only, and failed attempts remain available for reconciliation. Filesystem
deadlines are cooperative, so stalled I/O still needs external supervision.

An allocation-evidence hash and justification bind the supplied record without
establishing its truth or applicability. `pace_launch.pack_transport` and
`receive_transport` frame and verify the exact fixed inputs and an exclusive
receiver tree; no SSH/SFTP client or live transport is implemented. The launch
journal records the unique job name, script digest and reconciled Slurm ID. A
failed or ambiguous lookup leaves the attempt reserved and refuses a second
submission. These functions do not execute SSH, `sbatch`, `scontrol release` or
installation in this session.

PR #96 closed unmerged after its bounded recovery. Florin's replacement T030
epoch 6 preserves that work; Christopher remains the accountable human. New
intents bind the reviewed task actor alongside session and epoch. Historical
lookup checks the recorded authority at observation time; new effects require
current, unexpired authority. Retry synchronizes the existing intent and attempt
namespace before submission.

The owner-report archive and offline parser correction received scoped independent
acceptance at `1a49ee8`. Florin then ran the separately reviewed
`admission-followup-v3` helper at `58c92e28dfd437e8bc6fb34e6dca802fb472bccd`
on November 8 at **23:33:11 UTC (18:33:11 America/New_York)**. The
[exact report, provenance and seven helper snapshots](../../records/compute/2026-11-08-admission-followup/observation.json)
preserve this single successful follow-up; two identical owner transcripts
corroborate the same run. The v2 report, historical failure statuses, archived
helpers and parser bindings remain unchanged. No repeat owner collection is needed
for these observations.

The [follow-up payload](../../scripts/slurm/pace_followup.py) invokes only the
fixed quota executable, once, with a 45-second timeout. It holds the exact parent
directory descriptor, reads its Linux `mnt_id`, and retains only the matching
mountinfo record after checking the device identity. The mount stream is capped
at 1 MiB, 8,192 lines and 16 KiB per line; reaching a cap remains unknown. No
directory tree is enumerated and no full mount table is retained.

The cgroup read targets `/etc/slurm/cgroup.conf`, derived from the exact archived
report's `/etc/slurm/slurm.conf` observation. It does not infer a new site path or
search for alternatives. Held directory descriptors, no-follow opens and
before/after identities bind root-owned, non-writable ancestors and the final
regular file. At most eight specifically observed root-owned symlinks are
followed; targets containing `.` or `..` components are refused rather than
lexically changing their meaning. Failures retain the stage, component, numeric
errno when available and relevant component metadata, without exception text.
Only allowlisted configuration lines, including `CgroupJobIdPaths`, are retained;
missing, duplicate or failed fields remain unknown.

The existing confined transport route and 240-second session limit are unchanged.
The hard 155-second payload deadline includes frame emission. Reports bind all
imported helper hashes, use a separate output path and refuse overwrite; no
transport authentication or login banner bytes are saved. The validated quota
command's own display output is retained exactly. The completed owner command is
recorded in [Issue #29](https://github.com/florinbrunner/python-test-anchoring/issues/29#issuecomment-6718285120);
it must not be rerun merely to correct local interpretation.

All three follow-up observations returned `ok`:

| Observation | Meaning and limit |
| --- | --- |
| Scratch 283.4/300.0 GB, 94.5%; 128,026/1,000,000 files | About 16.6 GB displayed headroom across the user's projects; not reserved capacity or an independently established byte lower bound |
| Home 7.1/30.0 GB | User quota display only; no alternate course root is approved |
| Held course-parent mount is Lustre | Resolves mount identity; does not establish allocation charging or an upper bound on installed footprint |
| `ConstrainCores=yes`, `ConstrainRAMSpace=yes`, `ConstrainSwapSpace=yes` | Trusted traversal of the observed scheduler symlink succeeded; missing settings remain unknown, and login configuration is not effective job containment or whole-job termination proof |

The saved quota row has one trailing `WARNING` token. The offline controller parser
now recognizes exactly that optional suffix, while preserving the same conservative
capacity calculation and rejecting other schema changes. On this report the
conservative mixed-unit bound is negative, so admission still refuses. This means
sufficient byte headroom cannot be established; it does **not** mean the actual
quota was exceeded.

Storage is a current provisioning blocker. The nominal 16.6 GB displayed difference
is below the retained **17,937,284,439-byte installation** and
**18,528,255,489-byte runtime** phase budgets. Even interpreting the displayed
difference as GiB yields only about 17.82 decimal GB, below the provisional
installation budget. Those budgets still omit a verified allocation charging
bound and actual peak. The controller's unchanged conservative **20 GB** headroom
requirement also fails; the course ceiling does not reserve space in shared user
quota. The lead must reconcile a concrete capacity and installation plan before
any consequential storage choice or installation. Do not reclaim other projects,
change the course root or weaken the admission gate to fit the display.

Earlier path, association and QoS observations retain their original timestamps;
the follow-up did not refresh them. Quantitative filesystem allocation support,
actual job admission/containment, provisioning and runtime verification remain
pending. All five authorization/verification flags stay false. Owner-controlled
PACE access, the 20 GB ceiling, scientific and GPU/model gates, and November 19
readiness / November 26 recovery targets remain unchanged.

### Archived storage inventory — November 9, 2026

The separate [`storage-inventory-v4` payload](../../scripts/slurm/pace_storage.py)
and [validator](../../scripts/slurm/pace_storage_validation.py) now have an
[exact saved report, provenance and nine helper snapshots](../../records/compute/2026-11-09-storage-inventory/observation.json)
from reviewed head `672ed645`. Its observation time is **06:11:17 UTC
(01:11:17 America/New_York)**; the individual quota/job timestamps follow that
field and remain in the report. Florin selected **Inventory first**, then reported
**Still running** in the progress chat; the report subsequently appeared at its
expected local path. No terminal transcript or later human success statement is
claimed. Saving follows a validated frame and outer SSH exit 0 under the reviewed
helper's control flow; that inference is not a separately retained transport receipt.

The [17,161-byte report](../../records/compute/2026-11-09-storage-inventory/report.json)
is copied without reserialization. All nine inert snapshots match their Git bytes
and report hashes; all four retained command output digests and byte counts
recompute exactly. [Checksums](../../records/compute/2026-11-09-storage-inventory/SHA256SUMS)
bind the archive. Preserve the original local report until the lead verifies
exact-byte durable archival. Earlier reports and helpers remain unchanged.

| Latest observation | Meaning and limit |
| --- | --- |
| Native user usage `314568652*`, soft/hard `314572800` under the `kbytes` header; grace `6d19h4m24s`; files `128194*` | The arithmetic gap is 4,148 reported kbytes. Preserve both asterisks and grace; unit semantics and applicable limits remain unresolved, so positive byte headroom is unverified |
| Root-group block/file limits `0`; project/pool quota unknown | Does not establish unlimited overall capacity or course admission |
| Walk stopped at 80 seconds after 18,554 entries; root complete totals null | Partial metadata observation; aggregate usage is incomplete |
| `tid-lab/cache` observed 296,267,542,528 allocated bytes; complete totals null | Incomplete observation, not a cache-cleanup recommendation or reclaimable estimate |
| Jobs `6881548` RUNNING and `6881549` PENDING | Possible active consumers; no job-to-path linkage or authority to stop jobs |
| Exact home parent UID 3030262, candidate absent; native home quota unknown | No alternate course root or usable home capacity is established |

Four non-TID directories have complete per-directory traversal observations:

| Directory | Observed allocated bytes |
| --- | ---: |
| `soccer-twos-florin` | 556,204,032 |
| `soccer-twos-starter-main` | 9,700,753,408 |
| `soccer-twos-deprecated` | 1,386,319,872 |
| `ray_results_deprecated` | 3,738,845,184 |

Their arithmetic sum is **15,382,122,496 bytes**. The report explicitly retains
`snapshot_atomic=false` and `group_totals_additive=false`; this is not guaranteed
reclaimable space. Names and ownership do not prove obsolescence, active use or
disposal authority. Florin subsequently selected **Review contents and recommend**
for these four directories. The completed follow-up below does not authorize deletion,
select an installation route or establish the resulting quota headroom.

All five report flags remain false. A concrete owner-selected storage route,
verified applicable capacity, independently supported filesystem charging and
actual job containment remain gates before any installation. This archive does
not request another broad collection, cleanup, a CPU/GPU job or a root change.
Earlier compatibility, scratch course-root, association/QoS, mount and cgroup
observations retain their original timestamps; v4 did not refresh them.

This diagnostic records allocated (`st_blocks * 512`) and logical bytes grouped
by immediate children of `/storage/ice1/6/2/fbrunner3`, plus the largest observed
second-level groups directly under `tid-lab`. It reads metadata only. Deeper
names and file contents are not emitted. No files are marked disposable and no
number is presented as reclaimable space. Directory metadata can change during
the walk; this is not an atomic filesystem or quota snapshot.

All path traversal uses held directory descriptors and no-follow opens. Every
entry gets a Linux `O_PATH | O_NOFOLLOW` metadata descriptor and a bounded
`/proc/self/fdinfo` mount-ID comparison against the held root; device checks alone
would miss same-filesystem bind mounts. Missing descriptor support or mount
identity, foreign-owned entries, races and special files leave totals incomplete.
Symlinks are counted as link inodes without following their targets. Root/home
ancestors are opened without following symlinks and rechecked. The exact fallback
home parent and `python-test-anchoring` candidate are inspected only for metadata
and existence; unrelated home contents are never listed, and no home write occurs.

The walk is limited to 200,000 directory entries, depth 24, 64 immediate groups,
64 `tid-lab` groups and 80 seconds. Every enumerated entry consumes the entry cap,
including invalid names or failed metadata reads. Up to 20 `tid-lab` groups are
emitted in descending observed allocation order; omitted-group counts are explicit.
The depth and held-ancestor limits keep directory descriptors below 64. Incomplete
totals are null, with partial observed counts named separately. Hardlinks are
deduplicated within each reported group and the root total, while cross-group
links are flagged: overlapping group totals are not additive and do not establish
how many bytes any deletion would free. Sizes use the first observed identity of
each inode consistently across groups; a later identity or size change makes all
affected totals incomplete.

Native quota commands use the first trusted executable found among `/usr/bin/lfs`,
`/bin/lfs`, `/usr/sbin/lfs` and `/sbin/lfs`. Only `lfs --version`,
`lfs quota -u 3030262 /storage/ice1` and a quota query for the observed root GID are
allowed. The [upstream utility manual](https://raw.githubusercontent.com/lustre/lustre-release/master/Documentation/man1/lfs.1)
documents the version query; the [quota guide](https://wiki.lustre.org/Lustre_Quota_Administration)
and [Lustre manual](https://doc.lustre.org/lustre_manual.pdf) document user/group
quota queries. Raw unit-bearing headers are retained. A user and root-group result
does not establish every applicable group, project, default or pool constraint;
project/pool policy and unsupported native home quota remain explicitly unknown.
No `lctl`, quota mutation, all-users query or guessed home-quota command is used.

The only Slurm query is a fixed `squeue` request for UID 3030262, retaining job ID,
numeric UID and state. This follows the
[version-matched Slurm format and user options](https://raw.githubusercontent.com/SchedMD/slurm/slurm-26-05-4-1/doc/man/man1/squeue.1).
Unexpected UID/schema or incomplete output cannot establish an empty job list.
Observed active jobs flag possible consumers; absence of listed jobs never proves
files unused or disposable, because non-Slurm and other unobserved consumers may
exist. Command limits total 45 seconds, each output is capped at 4,096 bytes, and
at most 100 job rows are accepted. The 155-second hard payload deadline covers
cleanup and JSON emission; existing 240-second transport, 128 KiB report and
256 KiB stream bounds remain. All imported repository helper hashes are bound in
the report. All five authorization/verification flags remain false.

### Archived four-directory review — November 9, 2026

The [`directory-review-v5` payload](../../scripts/slurm/pace_directory_review.py)
and [strict validator](../../scripts/slurm/pace_directory_review_validation.py)
completed Florin's requested contents review using metadata only. The authority is
the progress chat's November 9 answer **Review contents and recommend**, referring
to exactly these roots under `/storage/ice1/6/2/fbrunner3`:

- `soccer-twos-starter-main`
- `ray_results_deprecated`
- `soccer-twos-deprecated`
- `soccer-twos-florin`

The [110,132-byte report, provenance and eleven helper snapshots](../../records/compute/2026-11-09-directory-review/observation.json)
retain the owner-run observation at **06:59:44 UTC (01:59:44 America/New_York)**
from reviewed head `b52fee0`. Florin reported successful saving and then confirmed
the exact local report path in the progress chat. No terminal transcript is
retained or reconstructed. Saving follows a validated frame and outer SSH exit 0
under the reviewed helper's control flow; that inference is separate from a
serialized outer SSH receipt, which the report does not contain. The raw
`review_by: 2026-11-08` field remains unchanged as historical helper metadata;
the actual observation occurred on November 9.

The [raw report](../../records/compute/2026-11-09-directory-review/report.json)
is copied without reserialization. The eleven inert helper snapshots match exact
Git blobs and every report helper hash. The unchanged transport's composition of
the archived v4 and v5 source bytes reproduces both component hashes and the
composed payload hash; the transport, validator and queue-output hashes also
recompute exactly. [Checksums](../../records/compute/2026-11-09-directory-review/SHA256SUMS)
bind the archive. Preserve the original local report until the lead verifies
remote exact-byte archival. Earlier reports, helpers and source bytes remain unchanged.

| Root | V5 status | Observed allocated bytes | Retention basis |
| --- | --- | ---: | --- |
| `soccer-twos-starter-main` | Complete | 9,700,753,408 | `FLORIN_AGENT` accounts for 8,825,675,776 bytes and `logs` for 638,267,392 bytes; selected names include trial metrics, parameters and checkpoints |
| `ray_results_deprecated` | Complete | 3,738,845,184 | Observed trial results and checkpoint filenames; the directory name does not establish disposal safety |
| `soccer-twos-deprecated` | Partial | 1,204,105,216 | Trial artifacts and logs remain; the 64 immediate-group limit leaves complete totals null |
| `soccer-twos-florin` | Complete | 556,204,032 | `ray_results` accounts for 346,517,504 bytes, alongside selected checkpoint and trial metadata filenames |

**Retain all four whole roots.** The partial walk records `group_limit=1` and
`time_limit=0`; it did not exhaust the shared 60-second budget. Its partial value
does not replace the earlier v4 complete observation. The new own-UID queue query
succeeded with no rows at **07:00:36 UTC**, so no per-job query ran.
`scope_complete` and `sole_consumers_verified` remain false. An empty queue does
not establish that the directories are idle or disposable.

The visible `.mypy_cache` and `__pycache__` groups sum arithmetically to
**18,694,144 allocated bytes**, which is immaterial to the 20 GB capacity
requirement. This is not verified reclaimable space or cleanup authority. Backups
and Git cleanliness remain unknown. At this observation, the consequential
capacity-route choice was pending; the subsequent conditional soccer route is
recorded in the current decision above. This review did not refresh
quota or earlier compatibility, course-root, association/QoS, mount and cgroup
observations, and it supplies no new installation capacity.

Each root gets observed allocated/logical bytes and type counts, up to 64 immediate
child groups, the 16 largest observed groups with omitted counts, eight largest
observed regular filenames, and two filename examples for each checkpoint,
metrics, log and trial-metadata category. Relative paths are capped at 384 bytes.
Names and categories are hints for owner review, not evidence that files are
disposable. Local clones and selected checkpoints are not verified backups;
`progress.csv`, `result.json`, event files and trial parameters may be unique
evidence. Git metadata records only the root `.git` entry's presence/type.
Cleanliness and verified backups remain unknown, and no Git command, config,
worktree pointer, checkpoint, pickle or other file body is read.

The shared traversal budget is 40,000 entries and 60 seconds across all four roots,
with depth 16 and fewer than 64 directory descriptors. Invalid/error entries consume
the budget. Held ancestors, descriptor identities and mount IDs are rechecked;
symlinks and same-device bind mounts are not followed, including mounted regular
files or a mounted root. Partial totals stay null. Totals are non-atomic and
non-additive, including across roots; they do not estimate reclaimable storage.

A fixed own-UID `squeue` read is followed by at most eight unique, strictly validated
job-ID queries through the trusted `/opt/slurm/current/bin/scontrol` executable.
The [version-matched command manual](https://raw.githubusercontent.com/SchedMD/slurm/slurm-26-05-4-1/doc/man/man1/scontrol.1)
documents `show job`; the collector requests no updates or extra detail. Each
bounded reply must recheck the requested job identity and UID 3030262. Only
`WorkDir`, `Command`, `StdOut` and `StdErr` path fields survive parsing; raw job
output and environment fields are never emitted. Spaces, command arguments,
conflicting keys and unsupported formats remain unknown. Path membership is
lexical only: outside paths are classified without traversal or symlink resolution.
Neither an empty queue nor a path match proves that all consumers are known or
that a directory is idle. Unresolved current jobs remain retention blockers.

Command timeout budgets total 34 seconds: ten for the queue plus eight queries
at three seconds each, with 4,096 captured bytes per command and 100 queue rows.
The 130-second hard deadline includes command cleanup and blocked report emission;
the existing 240-second session, 128 KiB report and 256 KiB stream bounds remain.
All five flags remain false. T+ID assets/jobs, earlier raw reports and snapshots,
the 20 GB ceiling, provisioning gates, November 19 readiness and November 26
recovery are unchanged. No deletion, installation, new traversal or job action is
authorized by this archive or recommendation.

## Conditional soccer source preservation — November 9, 2026

The new owner choice is recorded in the current decision above and
[Issue #29](https://github.com/florinbrunner/python-test-anchoring/issues/29#issuecomment-6735046333).
The `source-snapshot-v6` mode provides one read-only collection to compare the
stored PACE recipes with their Mac candidates and preserve eligible PACE-only
edits. It is separate from v5, which collected metadata without file contents.
The old report and helper snapshots remain unchanged.

The [snapshot payload](../../scripts/slurm/pace_source_snapshot.py) stays within
the same four named roots. It selects root recipe files with `.py`, `.sh`,
`.sbatch`, `.batch`, `.yaml`, `.yml`, `.toml`, `.ini` and `.cfg` suffixes,
`requirements` inputs and explicitly named dependency records. It also discovers
eligible files within `FLORIN_AGENT`, `FLORIN_AGENT_BEST`,
`FLORIN_AGENT_SUBMISSION`, `FLORIN_AGENT_SIMPLE`, `ceia_baseline_agent`,
`pace_project`, `pace_scripts`, `scripts`, `configs`, `tests`, `test`,
`example_player_agent`, `example_team_agent` and `submission`.
JSON files beneath `configs` are eligible configuration inputs. The exact
selection predicates are part of the reviewed payload and validator.

Source traversal excludes Git internals, hidden directories, caches,
environments, checkpoint trees, outputs, logs and
`corl_2026_template_cameraready`. A separate narrow selection retains only
`params.json` from bounded trial paths in the known result locations; it never
reads `params.pkl`, checkpoint bodies or metrics. A fixed scope can miss other
recipes; its completion means completion of that scope, not proof that an
experiment can be rebuilt. Limits, unsafe entries, changed files and failed
reads remain explicit incomplete evidence.

The shared entry budget is 40,000, source depth is at most 16 and trial paths
have at most six components. At most 1,024 source files and 128 trial files are
retained, with 256 KiB per file, 4 MiB total source bytes and 1 MiB trial bytes.
The walk has a 90-second budget and a 150-second hard deadline; transport remains
bounded to 240 seconds. Only v6 permits an 8 MiB report and 12 MiB session stream.
Earlier mode limits do not change. Held no-follow descriptors, owner and mount
checks, and before/after file identities protect the selected reads. No inspected
project code is imported or executed, and no pickle is deserialized.

The owner completed both commands below at reviewed helper head
`eb4f01109c3558fee0716c67a66a4b3e402f764e`. The
[observation receipt](https://github.com/florinbrunner/python-test-anchoring/pull/110#issuecomment-6745347886)
records exact artifact sizes and hashes, independent validation and the incomplete
trial scope. Both private output files now exist; do not rerun these historical
commands or overwrite the files. They were run from the reviewed worktree
`/Users/florinbrunner/Documents/CSE 8803/course-project-T030-e6-62078662`.
The main checkout does not yet contain v6. Collection used a manual local terminal:

```sh
python3 -m scripts.slurm.pace_preflight collect --mode source-snapshot-v6 \
  --report '/Users/florinbrunner/Documents/CSE 8803/course-project/.agent-state/pace-source-snapshot-T030-e6.json'
```

Authentication remains manual through the existing confined route. The v6 frame
is suppressed from terminal display. The exclusive mode-0600 report contains
the exact selected bytes encoded as Base64, their hashes and reviewed helper
provenance. Base64 is not encryption: keep the report private, do not paste it
into chat, and do not commit its source/config bodies. There is no deletion
operation or automatic collection retry.

The [offline comparison](../../scripts/slurm/pace_source_compare.py) needs no
authentication and does not extract or overwrite project files:

```sh
python3 -m scripts.slurm.pace_source_compare \
  --report '/Users/florinbrunner/Documents/CSE 8803/course-project/.agent-state/pace-source-snapshot-T030-e6.json' \
  --comparison '/Users/florinbrunner/Documents/CSE 8803/course-project/.agent-state/pace-source-comparison-T030-e6.json'
```

It compares `soccer-twos-starter-main` and `soccer-twos-florin` with their
same-named directories under `/Users/florinbrunner/Documents`. For remote
`soccer-twos-deprecated`, it checks `soccer-twos-starter-original` and
`soccer-twos-starter-v2` as alternatives. `ray_results_deprecated` has preserved
trial inputs without a presumed local source-tree counterpart. Comparison
output contains path/hash/status metadata and remains private pending review.
Both commands refuse existing output files; reconcile any partial or completed
prior attempt before retrying.

Florin/T030 owns the private artifacts; the progress-chat reproduction audit and
lead integration consume them. Retain unique selected bytes until their durable
local replacement is verified and those consumers no longer need the original.
The existing provisioning plan records this retention and next action. Repository
records may contain only reviewed safe manifests, hashes and findings. Neither
successful collection nor byte equality establishes a runnable dependency
environment, resolves the legacy launcher mismatch, proves sole consumers or
authorizes the helper to clean up. The owner condition must be evaluated from
the combined evidence before a separate exact-path cleanup action is used.
No new quota, installation or model-run authority follows from the snapshot.

## Separate soccer cleanup preparation

The dedicated cleanup runner and payload are separate from the read-only v6
collector. Preparation is not permission to run unreviewed code. The lead must
record scoped acceptance of the exact final head and technical CI before the
progress chat gives Florin a manual command. Full T030 acceptance remains withheld.

The fixed deletion scope is only these four paths:

- `/storage/ice1/6/2/fbrunner3/soccer-twos-starter-main`
- `/storage/ice1/6/2/fbrunner3/ray_results_deprecated`
- `/storage/ice1/6/2/fbrunner3/soccer-twos-deprecated`
- `/storage/ice1/6/2/fbrunner3/soccer-twos-florin`

There are no caller-selected roots or wildcard expansions. T+ID, other projects,
Home assets, environments outside these roots, and every existing Mac project
remain outside this action. The accepted private recovery manifest and source
snapshot identities bind the preparation; local recovery files are rehashed
before transport. The original private evidence remains unchanged.

Admission must finish before the first unlink. It checks the expected root
identities, ownership, ancestors and mount boundary; a bounded whole-tree metadata
walk; and equality of the eligible source path/hash sets. New, missing or changed
eligible source, incomplete traversal, unexpected objects and failed checks stop
all deletion. The existing read-only source helpers retain their reviewed bytes.

A successful current own-UID Slurm query must contain no jobs. The original strict runner also
checks the execution login host's own-UID processes for observable use of the
admitted tree. Unknown or incomplete inspection is a veto. It never cancels a job
or kills another process. The queue is checked again before mutation and between
roots. These observations do not prove sole consumers across the cluster: ad hoc
processes on other hosts and later submissions remain outside their coverage.
Florin must use a quiet execution window, without starting soccer work or changing
these trees while the command runs. `--quiet-window` acknowledges that operational
condition; it does not request new cleanup authority or claim an exclusive lock.

Deletion proceeds one root at a time through held no-follow directory descriptors,
with immediate identity and mount checks. It stops on the first unexpected change,
limit or error. Descriptor checks do not make check-and-unlink atomic against a
concurrent same-UID writer. No inspected project code or serialized checkpoint is
executed. The remote helper has a 360-second hard deadline; the local session is
bounded to 420 seconds.

The original `--execute` handoff at head `96813952570f83b799625f97f7b4b205d245c68c`
is consumed. Its exclusive receipt is
`.agent-state/pace-soccer-cleanup-T030-e6.jsonl`: 3,891 bytes, SHA-256
`e8c8afed94c99af606bf998775133670e9b5933c2e3951778fc7497399ed380c`.
Operation `602d9106-96e2-4aa4-8784-bb72695f2d76` finished with `refused` during
admission, no mutation attempt and zero mutations. The lead validated its
reviewed code and operation-specific payload hashes, recovery bindings and event
sequence; local Python and SSH processes exited. The original receipt remains
private and unchanged. It establishes neither an active consumer nor a particular
process-security policy, deletion-permission failure or reclaimed capacity.

A separate `--diagnose` mode repeats bounded admission through an entry point
that never invokes cleanup or deletion. It preserves permission failures as
refusals and reports only fixed probe/stage labels, numeric process identifiers, error numbers and whether
own-UID classification succeeded, with the fixed reason `proc_permission_denied`.
It does not retain command lines, environment, memory-map contents, descriptor
targets or raw exception text. A successful diagnostic means admission passed
at that observation; it cannot authorize or report cleanup. Diagnostic event
validation rejects mutation events. Its single manual operation used the separate
exclusive receipt `.agent-state/pace-soccer-admission-diagnostic-T030-e6.jsonl`.

That diagnostic is now consumed. Operation `9bc68796-f421-413c-8146-372806930f75`
at head `8224b258cb459b5dfe02714b3162689fd13f0f63` finished with `refused` at
2026-11-09 22:49:32 UTC, before any mutation attempt. Its five-record receipt is
4,121 bytes, SHA-256
`4058f3ee1dd4844e432b29e40034f8506ae2a1955d1ea4687100986d8f5cc700`.
The denied probe was `cwd_stat` in the `consumers` stage, PID `3154631`, errno `13`,
with `uid_classified=true`. That classification means an earlier snapshot matched
UID 3030262 in at least one of the process's four UID fields. It does not identify
the program, prove a soccer consumer, establish stable PID identity at the denied
lookup, identify the permission mechanism, or prove the original refusal had the
same cause. The lead verified the exact code/payload and recovery/source bindings,
event sequence, matching local refusal and stopped local runner. The independent
assessment found no demonstrated helper defect. Preserve both receipts; do not
rerun either consumed command. The [outcome and assessment](https://github.com/florinbrunner/python-test-anchoring/issues/29#issuecomment-6753643575)
retain the exact interpretation.

Any subsequent operation requires fresh exact-head acceptance and technical CI.
The progress-chat handoff must pin the reviewed Git head and code digest and give
the new command only once. Diagnostic completion itself grants no cleanup retry.
The offline `--print-code-sha256` option reports current bytes; it is not a review
and must not be used to self-approve changed code. Authentication stays in the owner's Terminal; the lead must not start
SSH, automate Terminal or handle authentication responses. The receipt path must
be new. The runner creates it exclusively before transport and retains bounded
phase/progress evidence without authentication text or source/config bodies.

A missing completion record, disconnect or timeout means **outcome unknown**;
it does not mean nothing was deleted. A recorded partial failure likewise retains
all evidence and stops. Do not rerun, replace the receipt or start a second operation.
Allow the bounded remote lifetime to end and reconcile the remaining exact roots
read-only before deciding any continuation. The progress chat owns the user's
command-outcome handoff; the lead owns receipt interpretation and next action.

Before/after quota observations retain their own timestamps, native units,
statuses and warnings. Root absence and capacity are separate findings. A failed
post-cleanup quota check does not undo a completed deletion or establish capacity.
The historical root observations sum arithmetically to 15,382,122,496 allocated
bytes; this is neither guaranteed reclaimable space nor enough to promise the
conservative 20 GB admission requirement. No installation, alternate root, model
load/download, CPU/GPU job or research run follows automatically from cleanup.

## Owner-attested cleanup amendment

After the recorded diagnostic refusal, Florin stated that nothing should be using
soccer-twos and authorized trying removal with graceful failure. This is a narrow
change to the consumer-assurance basis, not evidence that the denied process was
harmless or that PACE prohibited deletion. The lead verified the direct human
message and recorded [branch ownership and scope](https://github.com/florinbrunner/python-test-anchoring/pull/110#issuecomment-6754025827).

The distinct `cleanup-owner-attested` mode requires
`--execute --owner-attested-idle --quiet-window`. Its plan requires
`owner_attested_idle` to be exactly true; that attestation is retained in each
remote event and the local prepared/dispatch/outcome receipt records. Legacy
cleanup and diagnostic modes remain strict. The new route binds the owner's
idle-soccer assurance into its plan and durable receipt. At most 64 sanitized
permission-denial records may be retained; exceeding that bound refuses the
operation. Only detail probes of already UID-classified processes qualify;
UID discovery, identity reads and snapshot changes remain strict. Readable probes
and remaining processes are still checked after a denial.
Incomplete process permission observations remain explicitly incomplete;
any observed consumer conflict still vetoes cleanup. Recovery/source equality,
the fixed four paths, no-follow directory descriptors, ownership and mount checks,
successful empty queue checks and operation bounds remain required. Unrelated
filesystem errors and unknown process ownership are not excused by attestation.
Keep soccer experiments stopped throughout the operation. Linux may unlink an
open file successfully, so a graceful filesystem failure policy does not prove
inactivity or prevent a later writer.

Preserve the existing stop on the first unexpected filesystem error. The receipt
records completed roots and confirmed mutation counts/partial progress, not a
per-file inventory or an atomic rollback. A mutation attempt followed by error is
partial, including when no removal was confirmed. Missing final evidence is
unknown; never retry or overwrite a receipt to find out what happened. The new
exclusive path is
`.agent-state/pace-soccer-owner-attested-cleanup-T030-e6.jsonl`; both earlier paths
remain consumed. After independent review and technical CI, Florin ran the new
command once. The [reconciled outcome](https://github.com/florinbrunner/python-test-anchoring/issues/29#issuecomment-6755030523)
records `removed` at 2026-11-10 00:09:12 UTC. The 38,663-byte private receipt has
SHA-256 `31da2ae18aa6fd50902e3cf87177df4f62812f0ca4f7351c66bd82668e70b5d4`;
operation `8d5c2345-cbda-4463-8ba2-e2b1c26e50a9`. Its 105 complete local records
contain 102 contiguous remote events. All four roots completed, then
`roots_absent`, `quota_after` and matching final/local removal outcomes, with
11,156 mutations. Five permission-denied process details remain recorded as
incomplete. The reviewed helper digest and regenerated payload match, all recovery
and source bindings validate, and the local runner exited. All three commands
are now consumed; retain their evidence without retries or overwrites.

The earlier 188-line home sketch remains byte-identical under
`.agent-state/T030-home-assessment-paused/pace_home.py`. The separately authorized
read-only assessment subsequently completed and is reconciled below. Scratch
still has only 13.44 GB nominal headroom. The home candidate
`/home/hice1/fbrunner3/python-test-anchoring` now has supporting capacity evidence,
but remains an unapproved installation root. Neither cleanup nor assessment
clears provisioning or the scientific/model/GPU gates.

## Read-only home assessment

The separately authorized `home-assessment-v1` mode observes only
`/home/hice1/fbrunner3` and metadata/existence of its `python-test-anchoring`
child. It does not list home contents, read source/configuration files, create a
write probe or install anything. The original paused sketch remains unchanged;
the continuation uses a separate [collector](../../scripts/slurm/pace_home.py),
[strict validator](../../scripts/slurm/pace_home_validation.py) and the existing
manual preflight transport. Fresh exact-head review and technical CI are required
before the progress chat provides one command with a new exclusive report path.

Held no-follow descriptors bind parent/candidate identities and mount observations
around quota collection. The report retains bounded fdinfo evidence, the selected
mountinfo line and complete-stream digest, filesystem/source/options and raw
statvfs counters. Races, ambiguous mounts and unavailable evidence are explicit.
Shared-filesystem available bytes/inodes do not establish a user's quota or an
allocation-charging bound; unavailable inode counters remain unknown.

Only trusted fixed-candidate quota tools are queried, with version and exact
current-user argv `quota -u -v -w -f -- OBSERVED_MOUNT`. In
[upstream quota-tools](https://kernel.googlesource.com/pub/scm/utils/quota/quota-tools/+/refs/heads/master/quota.c),
`-f` selects explicit filesystems and no user operand selects the invoking UID.
The actual installed build and raw unit-bearing output remain evidence to review;
this collector does not infer parser support, unlimited capacity or admission.
Native NFS quota may contact a read-only quota service. The existing bounded
command helper retains stdout, argv, timestamps, exit/status and hash; stderr is
not retained and must not be described as empty. Historical PACE display observations remain separate; this mode does not refresh
that display or treat it as native filesystem admission evidence.

Bounds are 155 seconds for the remote payload, 15 seconds per native quota query,
5 seconds for version, 4,096 captured bytes per command and fdinfo observation,
and a mountinfo scan capped at 1 MiB / 8,192 lines / 16 KiB per line. Existing
transport limits remain 240 seconds, a 131,072-byte report and a 262,144-byte
stream. The mode binds component, composed-payload, transport, validator and
imported-helper hashes and creates the report exclusively; it does not overwrite
a previous collection. Authentication stays in the owner's Terminal and outside
the saved metadata.

All authority flags remain false, including `home_root_approved` and
`capacity_verified`. Access/default ACL applicability, permission suitability,
allocation charging, installed peak and unverified group/project/pool limits stay
unknown. No ACL command or mode-bit-only suitability inference is used. The
assessment can support a subsequent concrete capacity decision; it cannot approve
home installation, lower the existing 20 GB / 200,000-entry admission requirements,
or clear containment, model, GPU or scientific gates.

### Completed home observation and capacity derivation

The owner-manual collection at reviewed head
`33aae170771a18d79a648eeb94855b5d8364c55c` completed at
**2026-11-10 03:55:42 UTC**. The [evidence archive](../../records/compute/2026-11-10-home-assessment/observation.json)
retains the exact 12,163-byte report and eleven helper snapshots. Report SHA-256
is `0393ff00f162c156ab225ccc80fccfffc92a0d0bd54605b0068619f85d29c083`.
The strict validator, regenerated payload, helper and canonical metadata bindings
passed; the local collection runner exited. The manual command is consumed.
Retain the original report, cleanup receipts, source evidence and private recovery.

The expected-UID home parent remained a private mode-0700 directory, the course
child remained absent, and the selected NFS4 mount binding was stable. Its options
include `rw,nosuid,noatime`, with no observed `noexec`. These observations support
using the candidate in a concrete plan; they are not a runtime-execution test or
proof of every applicable permission or server policy.

The native 4.09 quota reply reports **7,479,056 blocks used** against equal soft
and hard limits of **31,457,280 blocks**. Version-specific primary sources describe
the historical blocks label as kbytes and define a 1,024-byte quota block
([quota.1](https://sources.debian.org/src/quota/4.09-1/quota.1/),
[quota.h](https://sources.debian.org/src/quota/4.09-1/quota.h/)). The separate
derivation is `(31,457,280 - 7,479,056) * 1,024 = 24,553,701,376 bytes`:
**24.55 GB nominal user headroom**, **4,553,701,376 bytes above** the unchanged
20 GB admission floor. The raw report's unknown unit/verification fields are
preserved rather than rewritten. The file-limit value `4294967295` may reflect
an RPC maximum representation; it does not certify billions of available entries.
Shared filesystem free space is separate from the user's quota.

The 32,768-byte statvfs fragment size is an observation, not an independently
justified server charging bound. The provisional installation estimate remains
provisional until complete staged-wheel layout, actual venv paths and course usage
are admitted. At the assessment stage, the installer and launcher still bound
scratch. The home adaptation and connected runner described below are now
implemented; the owner-approved amendment still needs exact package review.
The current task retains a 20 GB course
ceiling and exact wheel locks. Entry accounting and the CPU request remain bounded,
with their particular values identified as engineering defaults below. The concrete
adapter must state its estimates and failure behavior before execution.
No new metadata-only collection is needed to recommend the home candidate.

### Revised home provisioning scope

The November 10 revision distinguishes actual quota and scheduler constraints
from project choices. [PR88](https://github.com/florinbrunner/python-test-anchoring/pull/88)
proposed the 20 GB budget; the agent lead in
[Issue89](https://github.com/florinbrunner/python-test-anchoring/issues/89) and
[catalog PR90](https://github.com/florinbrunner/python-test-anchoring/pull/90)
made it a reviewed T030 acceptance criterion. No direct owner instruction choosing
that number was found in the inspected original Issues/PRs. It remains the current
task ceiling; increasing it would require an explicit reviewed task/plan amendment.
The repeated 20 GB free-space floor was a separate conservative implementation
choice, not a necessary consequence of that ceiling.

The [concrete proposal](../../records/compute/pace-provisioning-plan.json) keeps
all writes below `/home/hice1/fbrunner3/python-test-anchoring`, created privately
and exclusively only after fresh admission. It proposes one held CPU job on
`coc-cpu` / `coc` / `coc-ice`: **2 CPUs, 8 GiB, 30 minutes, zero GPUs and no
requeue**. Inputs are the existing 198 hash-locked wheels (4,264,939,436 compressed
bytes) and staging-only pip 26.3 (1,950,951 compressed bytes). It permits no
additional packages, model downloads or installed-code execution after metadata
inventory.

The simplified storage policy retains the **20 GB total course budget** and
**2 GB checkout/log/result reserve**. At each material phase, let `U` be current
course usage, `A` the estimated maximum **additional concurrent usage** of the
next admitted phase, and `R` the unconsumed reserve. Require `U + A + R <= 20 GB` for the course
budget and `A + R` to fit both fresh native-user and shared-filesystem headroom.
Staged files already belong to `U` and already reduce reported free quota; count
them once. Reserve already used is likewise included in `U`. Apply the same
total-versus-additional distinction to entry accounting.

Derive `A` directly from that phase layout, including extraction,
metadata, wrappers and temporary overlap. Do not subtract estimated current usage
from an unrelated full-peak estimate. Before pip, use every fully verified wheel,
the actual empty-venv scheme and observed course usage. The observed 32 KiB
filesystem fragment size is an initial rounding estimate, checked against actual
course allocation and native quota during ordinary staging. Document and review
necessary recalibration before dependent installation. No separate mandatory probe
or universal server charging guarantee is required. The explicit reserve provides
margin; neither estimates nor polling impose a server-enforced course quota.
Non-atomic measurements, other home activity and unexpected temporary charges can
still cause a partial failure. Historical report flags remain unchanged.

The former roughly 0.29 GB margin above a repeated 20 GB free-space floor was an
artifact of that extra requirement, not evidence that only 0.29 GB remained for
installation. The new proposal removes that requirement. It does not establish
the actual installed peak or promise that the complete layout fits. The 200,000
entry cap and 2 CPU / 8 GiB / 30-minute request are adjustable engineering defaults,
not established PACE maxima or direct owner numerical requirements. Keep bounded
accounting and verify current scheduler policy when preparing the command.
The 6 GB runtime-cache allowance stays disabled; later runtime use needs its own
reviewed phase budget and any verified staging disposal.

Florin subsequently approved the exact home-root/write/download/CPU scope in the
lead chat, as recorded in the plan's original-source provenance. The lead must
finish independent review of the newly bound command artifacts, meaningful checks,
audit and technical CI before the manual handoff. The earlier binary question and
the home scope question are no longer pending. Defaults do not each require another
owner decision; the approval covers only the stated single attempt and resources.

The initial command has one recorded submission and no automatic retry or cleanup.
Never repeat an ambiguous submission. Once a failed job is known stopped and its
partial artifacts are reconciled, a controlled retry can be reviewed within
explicitly authorized aggregate resources; one attempt is not a permanent ban.
Preserve evidence, exact wheel locks, course-path confinement and other-project
boundaries. November 19 readiness and November 26 recovery remain the targets.

### Implemented controller correction

Immediately before pip, the controller now consumes the supervised layout result
instead of demanding the full course budget again. The receipt binds its input
specification, reviewed files, target venv and staged-wheel identities; its digest
must match the supervised worker output. Fresh whole-course usage and matching
measurements of the disjoint checkout, log and current-attempt trees determine
unconsumed reserve. Existing staging receives no reserve credit. Inconsistent
measurements, exhausted receipt space, altered inputs or insufficient remaining
byte/entry capacity stop before pip and retain failure evidence.

The remaining growth is checked against fresh native-user and filesystem headroom,
while current usage plus that growth must fit the total course ceiling. Finite
remaining controller receipts are included. Initial, staging, bootstrap and venv
admission now use their finite phase requirements as described below. The manual
command remains required work. These corrections are local engineering, not
remote provisioning or permission to run a command.

### Native home admission adapter

The provisioning path now fixes the course root to
`/home/hice1/fbrunner3/python-test-anchoring` across its input bundle, intent,
receiver, batch and installer. A caller cannot substitute the former scratch root
or another home directory. Historical collectors and archived reports retain
their original roots and bytes.

The new native quota adapter validates the unchanged home observer's result and
binds the expected UID, private parent/candidate, current NFS4 mount/source and
trusted quota command. It parses one unscaled quota-tools 4.09 user row in
1,024-byte units and rejects ambiguous, exceeded, stale or unknown byte limits.
Finite reported file limits constrain available entries. When both file limits
are the RPC maximum, that uncertainty remains explicit; fresh shared-filesystem
entry availability is observed capacity, not a reserved user allowance. The
original report's unknown fields and false authorization flags are unchanged.

Runtime observations use the unchanged collector's real alarm inside an isolated
Python child, with bounded output and the caller's deadline. The supervisor
signals the child's process group and confirms the direct child was reaped; it
does not establish whole-job containment or termination. Those checks remain part
of the connected scheduler path and remain unverified at runtime. No remote observation was executed for this
local change.

The owner-manual runner below connects the prepared-root, upload and REVIEW
adapters. Local source bindings and upload framing do not authenticate an owner
decision or establish scheduler termination; those obligations remain explicit. Recheck fresh authority before each new effect.
Historical lease expiry is not extended or reinterpreted, and a REVIEW reservation grants no home-write or job
authority. The original owner scope decision is now recorded; exact-command review
of the resulting amended package remains necessary.

### REVIEW reservation and owner scope

The launch adapter accepts a versioned REVIEW admission backed by retained CLI
status and exact reviewed plan bytes. It checks the actual T030 state, epoch,
actor, author session, PR and submitted head against the exported intent. The
compact record binds the full status hash, ledger head, real server observation
time and attempt. The old implementation lease remains historical identity; its
expired deadline is neither extended nor converted into a REVIEW deadline.

New effects also require an explicitly authorized home proposal in the exact
reviewed plan and its matching owner decision source. The current plan records
Florin's direct approval and exact message provenance. Parsing a snapshot, a hash
or a source URL cannot establish authenticity or human approval: the manual caller
must obtain actual ledger status and verify the original owner decision. Inert
fixtures supply no authority.

The receiver rechecks after validating the complete frame and immediately before
root creation. First-attempt submission checks precede its first write and its
single submit callback. Release rechecks current authority for the same approved
attempt; the earlier pre-submit quota/path record remains historical. A held job
will obtain fresh quota at entry. Historical lease admissions permit lookup and
reconciliation only, with no new submission or release. Expiry after a durable
submission/release marker leaves an uncertain attempt for reconciliation rather
than an automatic retry.

The prepared-root path admits the actual existing private export and launch
journals instead of reusing an absent-root observation. Release retains the exact
status and reviewed plan sources with their same-attempt binding; job entry checks
the durable intent, job, admission and release chain and refuses stale authority
before provisioning. The manual caller obtains actual CLI status at the fixed
post-authentication root, submission and release boundaries. Its scheduler adapter
checks the exact owned job and preserves uncertain termination outcomes. No command
is ready for owner execution until its newly bound prepared artifacts are reviewed;
the home-write/download/CPU scope is approved by the recorded direct answer.

### Admission for each material phase

The November 10 implementation uses a staged decision: admit the next bounded
phase, measure its result, then admit dependent work. It does not pretend that the
archived aggregate ZIP counts reveal every future installation path. Exact
verified-wheel layout remains the gate before pip, including its temporary overlap.

The initial intent binds staging requirements from the 198 pinned inference
wheels and one pip bootstrap wheel. Their 4,266,890,387 compressed bytes require
an estimated 4,276,813,824 staging bytes at 32 KiB rounding, before explicit
startup-directory growth and unconsumed reserve. Checkout/export bytes already
belong to the 2 GB reserve and are not added twice. Entry demand enumerates the
export, startup directories, wheels and controller records instead of demanding
another 200,000 free entries.

At job/controller entry and before staging, bootstrap extraction and empty-venv
creation, the shared accountant measures whole-course usage and stable disjoint
checkout/log/attempt usage. It subtracts consumed record reserve once, checks the
whole-course ceiling separately, and compares only additional growth plus
unconsumed reserve with fresh native/shared headroom. Primitive subtree allowances
include existing subtree usage once. Bootstrap extraction uses its verified wheel
layout. The existing 256,000,000-byte empty-venv allowance is an explicit estimate
with a finite entry count and a measurement afterward. A shortfall or inconsistent
measurement stops before the dependent effect and retains the partial outcome.

The legacy `allocation_unit_upper_bound` identifier now denotes the reviewed
rounding estimate and its recorded provenance, rather than a universal server
charging guarantee. Measurements are never reduced below observed allocation.
An unsupported observation or growth beyond the phase estimate requires reviewed
recalibration before dependent work; it does not silently increase a budget or
trigger a new probe. The 20 GB total course ceiling is unchanged, and neither the
complete installed peak nor a successful remote attempt has been established.

### Owner-manual upload transport

The separate `pace_manual_transport.py` module provides a bounded text upload for
the existing gateway route. It preserves the policy/VPN checks, fixed namespace
and principal, strict host keys, and disabled forwarding/control sharing. Only
this command's gateway terminal echo is disabled; shared configuration is unchanged.
The owner authenticates interactively. Payload bytes wait for the exact operation's
post-authentication READY marker, then use bounded base64 lines with independently
supplied length and SHA-256. The remote stdlib bootstrap verifies the complete
frame in memory before exposing its bytes to a later reviewed caller.

The transfer completion marker means only that the upload was verified. It does
not mean that provisioning was authorized, a job was submitted or a job stopped.
Authentication is displayed to the owner and is not saved. Local timeout cleanup
is limited to the owned SSH child and cannot establish remote job termination.
The transport module has no generic uploaded-code execution endpoint. The separate
runner below supplies the fixed reviewed program and scheduler reconciliation.

### Connected manual runner and exact-job reconciliation

`pace_provision_runner prepare` creates an exclusive local package from committed
fixed controller files, the reviewed plan and supplied allocation evidence. It
emits the export, immutable attempt/operation bindings, three requests, exact
command hashes and engineering-review requirements. Preparation also works while
the proposal is unauthorized, so the concrete action can be reviewed before an
owner decision. It does not connect to PACE or enable execution.

The `launch`, `reconcile` and `cancel` modes require an interactive owner terminal,
the approved source-bound plan and a separate engineering review of the exact
prepared command set. The review record binds the manifest and source commit to
a distinct reviewer session and an exact marker fetched from the existing PR110
comment. It is an engineering review, not human approval or full T030 acceptance.
The original human decision was verified in the lead chat and is recorded in this
plan amendment. The previous disabled proposal still refuses operational modes
before GitHub review/status acquisition or SSH; the new authorized package needs
its own exact engineering review before the owner-manual handoff.

The remote bootstrap verifies the bounded upload and every fixed module hash in
memory before loading reviewed code. A trusted fixed Python 3.11 handoff precedes
controller execution. Before creating the course root, an isolated child runs
the unchanged, bound home observer without depending on a nonexistent checkout.
After creation, the runner obtains prepared-root admission and makes one durable
held submission. Its three operation-bound authority exchanges obtain actual
`coordination.cli status` bytes from a clean, current main checkout after
authentication and immediately before root creation, submission and release.
Only those fixed phases are accepted; remote text cannot select local commands.

The scheduler adapter uses fixed trusted Slurm tools, checks the observed version,
limits command input/output and deadlines, and binds the unique job name, numeric
ID, UID/principal and cluster. Reconciliation uses the same retained intent and
receipt; it never resubmits or releases an uncertain attempt. Cancellation checks
fresh exact-job identity and restricts the server request by name, user, cluster
and ID. A terminal allocation row with matching identity and termination time is
scheduler evidence; missing rows, disagreement, accounting lag, successful
`scancel` or local SSH termination alone remain unknown. Escaped-process
containment is not inferred from scheduler state.

A separate operation-bound application result follows upload completion and is
saved to an exclusive local receipt. It must match the operation, attempt, mode
and fixed result schema. A failed session retains an overall unknown outcome and
unverified termination; a previously validated result is retained separately as
`validated_application_result`. `local_transport` records upload verification,
authority replies prepared (not proof of their delivery or remote action), fixed
diagnostic categories and incomplete byte counts. Unframed output and exception
messages are never saved. Only the exact outer SSH connection-close diagnostic
is accepted after a validated result; other output, duplicate results and foreign
protocol frames remain fatal. The corrected loader emits a fixed framed refusal
for import or validation errors instead of an unframed traceback.
The exact close diagnostic also accepts the doubled carriage return produced
when an SSH CRLF passes through PTY `OPOST`/`ONLCR`. This normalization applies
only to that fixed line. A nonzero transport exit still leaves the overall
receipt unknown, even when the application result and close diagnostic validate.

An already consumed launch with an original unknown receipt must not be prepared
or launched again. `prepare-reconciliation --package ORIGINAL --destination NEW
--launch-receipt ORIGINAL_RECEIPT --receipt ABSOLUTE_NEW_RECEIPT --author-session UUID`
creates only a separate review-requirements record. It binds the original launch
marker and receipt, original manifest and reconciliation bytes, the clean current
controller commit and client file hashes, and the fresh output path. It does not
change the original package or create another attempt. The original launch and
reconciliation requests must have identical intent, plan, modules and transport.

After a distinct engineering reviewer records that exact requirement set on
PR110, the owner-manual `reconcile-existing --package ORIGINAL --recovery NEW
--launch-receipt ORIGINAL_RECEIPT --main MAIN --review ORIGINAL_REVIEW
--recovery-review NEW_REVIEW --receipt ABSOLUTE_NEW_RECEIPT` verifies both reviews
and executes the original stored reconciliation command with the original request
bytes. The new reviewer must differ from the correction author. This path cannot
submit, release or request launch authority; historical reconciliation may retain
an exact recovered job receipt. Launch's original exact-source gate is unchanged.

The old remote loader and its original input hashes remain in force. If that
loader still fails, or the retained export/journals are missing, reconciliation
can remain inconclusive. Neither result implies that no remote job exists. No
automatic retry, cleanup, GPU/model work or other-project mutation is added.

The separate `pace_attempt_observer.py` module provides a read-only diagnostic
core for an original launch request and manifest, bound to an independently
reviewed manifest digest. It checks original intent, plan and module hashes as
data; it never loads the uploaded modules. Fixed stages identify original binding,
target platform, retained export, journal identity, submission chain, receipt
identity and scheduler observation failures. File observations retain numeric
identities and hashes, not contents or exception messages. Journal enumeration
stops at the first entry outside the fixed namespace. Only `squeue` and `sacct`
can reach the scheduler command boundary; there is no submission, release,
cancellation, journal repair or lock acquisition.

The replacement diagnostic independently attempts queue and accounting snapshots.
Each tool is checked against the pinned Slurm version with a 12-second limit; each
substantive query has its own 30-second limit inside a 150-second collector and
240-second manual session. Queue failure does not suppress accounting, or the
reverse. Both queries filter the original unique job name, user/UID and cluster.
Accounting uses explicit reviewed UTC start/end seconds (at most seven days),
allocation-only rows and duplicate history, without favorable state filtering.
Every command retains its arguments, status, exit, elapsed milliseconds, cleanup
flags, output byte count and hash. Only strictly validated candidate identity/state
fields are retained from its output; ambiguous or foreign records are rejected.

A missing receipt cannot produce a reconstructed receipt. Existing receipts must
pass the original journal hash chain. Missing, invalid, unavailable or empty
observations remain unknown. In particular, name-filtered accounting can omit a
held job without an Eligible timestamp; an empty history is never job-absence
proof. Conflicting queue/accounting IDs are recorded as a conflict and never
promoted to authority. These are engineering observations, not scientific results.

The separate `pace_attempt_observer_runner` packages that core without changing
either consumed operation. Local preparation uses:

```text
python -m scripts.slurm.pace_attempt_observer_runner prepare-observation \
  --source CLEAN_CURRENT_CHECKOUT --original ORIGINAL_PACKAGE --destination NEW_PACKAGE \
  --launch-receipt ORIGINAL_LAUNCH_RECEIPT --reconciliation-receipt CONSUMED_RECONCILIATION_RECEIPT \
  --receipt ABSOLUTE_NEW_RECEIPT --author-session CURRENT_TASK_SESSION \
  --epoch CURRENT_TASK_EPOCH --pr REPLACEMENT_PR \
  --window-start YYYY-MM-DDTHH:MM:SS --window-end YYYY-MM-DDTHH:MM:SS
```

This generates a fresh operation for the original attempt and binds the original
requests, manifest, review requirements, launch marker and both receipts. It also
binds the clean current commit, explicitly enumerated observer and client module
hashes, fixed loader, complete SSH argv and absolute output path. A distinct
engineering reviewer must review those exact requirements and record their digest
on the new replacement PR before a prepared command is handed to the owner.
The original PR110 review remains an immutable launch input; it cannot authorize
the replacement observer. Current actor/session/epoch/PR and the accounting window
are separately bound in the new package and exact command review. Preparation itself
does not contact PACE or establish the remote outcome.

The owner-terminal `observe-existing` mode takes `--package NEW_PACKAGE`,
`--original ORIGINAL_PACKAGE`, the same two receipt inputs, `--main CLEAN_MAIN`,
`--original-review ORIGINAL_REVIEW`, `--review NEW_REVIEW` and the bound `--receipt`.
Immediately before transport it verifies the current T030 review actor, session,
epoch, PR and current head; this is separate from the original launch binding.
An exclusive local started marker consumes the operation before SSH. A failed or
interrupted attempt retains that marker and writes a bounded receipt when possible;
even a missing receipt does not permit replay. A subsequent observation needs a
fresh preparation and review.

The remote loader imports only the reviewed current module closure. Original
module bytes remain data. Its protocol accepts observation frames only, with
bounded sanitized platform, file and scheduler facts; it has no authority-reply
phase. Overall status remains `unknown` and termination remains `unverified`,
including when scheduler evidence reports a terminal allocation. Neither runner
adds remote writes, job control, automatic retry or journal repair. The original launch, reconciliation and failed observer commands and their receipts
remain immutable and must not be retried.

After one strictly validated application frame, unexpected transport tails are
counted and hashed without retaining their text. They still fail the transport;
the observer waits for bounded local SSH exit and records that exit beside the
validated application result. This does not broaden accepted SSH chatter or turn
failed transport into success. The observation-only relay streams application
bytes without retaining a second copy; original launch/reconciliation relay
behavior and all launch guards remain unchanged.

The owner-run observer at source `2030fa6` retained valid platform/export/journal
and submission-chain facts, then a 12-second `squeue` timeout. It did not run
accounting. Its unexpected trailing output was discarded, so its contents cannot
be inferred or added to an allowlist. The [byte-exact saved receipt](../../records/compute/2026-11-10-attempt-observation/observation-receipt.json)
is retained with its [checksum](../../records/compute/2026-11-10-attempt-observation/SHA256SUMS).
The submission marker does not prove `sbatch` returned, the job exists or the
installation ran. November 19 readiness and November 26 recovery targets do not
relax this uncertainty or the remaining human validation gates.
