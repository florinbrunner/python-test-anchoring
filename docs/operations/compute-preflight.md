# Course compute preflight

## Current decision — November 7, 2026

**No-go for a model pilot.** The existing confined gateway is reachable, but its
required root-protected isolation check needs human sudo authentication. The
[current observation record](../../records/compute/2026-11-07-preflight.json)
has `launch_authorized: false`. Completing this preflight task does not authorize
T006, a GPU reservation, a model load or a download.

Florin's lead allocated T004 preparation to a Florin-owned agent in
[Issue #47](https://github.com/florinbrunner/python-test-anchoring/issues/47#issuecomment-6703311441).
Christopher remains the accountable compute owner. These checks used a separate
Mac-to-gateway SSH process with `BatchMode=yes`, a 10-second connection timeout,
`ControlMaster=no` and `ControlPath=none`; no existing SSH control session was reused.

| Current observation | Meaning and limit |
| --- | --- |
| Mac route to the gateway and default route use `en0` | This SSH connection stays on the ordinary Mac interface; no Mac GT VPN connection was started |
| Gateway login succeeds as `pipeline_user` on `benchmark-node-01` | Gateway access works; this is not PACE authentication |
| `tid-pace` namespace and a live `openconnect` PID exist | Presence alone does not verify current firewall policy, route confinement or successful VPN authentication |
| Gateway public route uses `eth0` | Ordinary host traffic is not routed into the PACE namespace by this observed route |
| `sudo -n /usr/local/sbin/tid-pace-policy-check` exits 1 with `sudo: a password is required` | Current protected policy verification is unavailable to this noninteractive session; stop before PACE access |

The installed policy helper compares the namespace's stateless `tid_pace_only`
nftables table with a root-protected expected fingerprint. Its readable source and
root ownership were inspected; its check did **not** pass because it was not run
with the required authentication. No forbidden-destination probes or tunnel-loss
test were performed, and the October T+ID proof remains historical evidence.
Do not infer present IPv4/IPv6/DNS confinement from namespace or process presence.

The next human step is the narrow policy check, without reconnecting GlobalProtect
or restarting the existing VPN:

```sh
ssh -t factcheck-hetzner 'sudo /usr/local/sbin/tid-pace-policy-check'
```

Florin enters the gateway sudo password only in his terminal, never in chat or a
record. A later dedicated course SSH session may also require GT password/Duo.
Policy success must be observed before that session; do not reuse a T+ID control
socket or claim that one terminal's sudo authentication unlocks another session.
If noninteractive sudo remains unavailable, the lead needs a dedicated interactive
course preflight session in which Florin completes sudo and any PACE password/Duo.
The login check must retain the installed helper's policy, live-PID and both
PACE-endpoint tunnel-route checks, then use SSH with `-F /dev/null`,
`ControlMaster=no`, `ControlPath=none`, `ForwardAgent=no`, strict host-key checking
and `/root/tid-pace/known-hosts`. Run only `hostname; id -un` first, followed by the
reviewed metadata commands in that same authorized session. Do not change sudoers,
copy credentials or assume an existing T+ID control socket grants course access.
The T+ID `check-pace.sh` wrapper removes/writes its own project receipts, so it was
read but not executed. Recovery of a missing/failed policy or tunnel needs its
separately scoped owner action, not an automatic restart or firewall exception.

## Bounded pilot preparation

The existing [O003 authorization](https://github.com/florinbrunner/python-test-anchoring/issues/26#issuecomment-6696926353)
already permits the first development pilot within **one GPU-hour on one GPU**;
do not ask for that budget again. Before its first job, retain a reviewed manifest
that binds the actual data approvals, generation requests, model/tokenizer and
environment revisions, exact commands and complete cost accounting. The first
model remains the pinned Llama revision below. A no-go record never substitutes for
those positive checks.

Propose `/storage/ice1/6/2/fbrunner3/python-test-anchoring` as a separate course root,
with owned environment and output directories beneath it. This path was not checked
or created. The lead must approve the namespace and verify quota, permissions and
retention before provisioning. Preserve T+ID's existing environment/cache contents;
any shared-cache use must have read-only access and approved model entitlement.
Cache presence does not prove the account's license acceptance or permission for
another teammate. No new license was accepted during this preflight.

After authentication, refresh only the needed PACE metadata: current `coc` account
and `coc-ice` QoS association, `coc-gpu` partition policy, an exact schedulable GPU
type with at least 40 GB, storage/quota and read access to the pinned model files.
Then construct a separately owned, pinned and audited inference environment and
verify its loader/tokenizer compatibility within the approved run plan. Do not
activate or modify the historical T+ID environment to obtain that proof.

The intended Slurm allocation is one node, one verified GPU of at least 40 GB and
at most 60 minutes. Exact GRES/constraint names, CPU/RAM request and job command
must use the refreshed policy and reviewed T003 adapter; none is assumed runnable
here. Every allocation, startup, failed attempt and replay consumes the same
one-GPU-hour ceiling; a retry receives only its remaining budget. Use course-owned
logs, atomic per-request outputs and cancellation of only the recorded course job.
Do not hold an idle interactive allocation or launch another job to hide a failure.

For one task with all three registered seeds, A/B has six generations and at most
24,576 output tokens; A–D has twelve and at most 49,152. Runtime throughput, prefill,
model startup and queue delay are still unmeasured for this course environment, so
these token counts do not establish a completion-time forecast. Choose the smallest
manifest that the measured setup can fit; retain failed attempts and stop within
the inclusive ceiling rather than silently extending it. No Slurm script was
submitted or presented as ready before the adapter/runtime facts exist.

Scoring can use the verified Mac Docker boundary from
[T002](sandbox.md), including its restricted pytest format and real reusable API
proof. PACE's missing Apptainer observation is therefore not itself a scoring
blocker. T002 does not authorize arbitrary candidate execution: the first dataset
task still needs the separately reviewed validation path, isolated witness evidence
and two actual human approvals. T003 generation preparation and T004 authentication
work can proceed independently of those signatures. T006 remains gated until all
required evidence and the run manifest are positively reviewed.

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

Next T004 records a course-specific directory, current quota, job policy, approved
pilot cap, model/license/access checks for each teammate, and environment construction.
Native Mistral weights/tokenizer require matching loader settings; do not assume the
HF tokenizer.json path. Hash files and lock the actual environment before evaluation.
Cache presence and prior serving evidence do not prove present runtime feasibility.
A documented no-go is an acceptable preflight result and does not authorize a job.
