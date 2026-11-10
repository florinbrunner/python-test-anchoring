# Infrastructure and compute boundaries

The Mac coordinates trusted development/analysis; PACE-ICE supplies offline GPU
inference. Both Hetzner boxes already support other projects. No deployment, job,
service, package, environment, database or firewall was changed there during setup.
Existing T+ID PACE assets were inspected read-only, not copied or activated.

## CI cost and shared Hetzner fallback

GitHub-hosted CI remains the default. Florin's [CI fallback decision](https://github.com/florinbrunner/python-test-anchoring/issues/40)
permits planning a move to `factcheck-hetzner` or `sf-hetzner-2` if cost warrants it.
Both already host private runners and services; existing workloads take priority.
No runner or host configuration changes were made for this contingency.

On November 7, 2026, Florin approved **$25 total paid GitHub CI** for this project
through December 3, 2026. His [November 10 amendment](https://github.com/florinbrunner/python-test-anchoring/issues/40#issuecomment-6778554527)
retains that initial budget and permits increasing the total ceiling to **$50 if
Actions becomes a bottleneck**. The lead records the need before using the extension.
Both amounts include already-incurred project charges and Actions compute, artifact
and cache storage; they are total budgets, not additional allowances or platform caps.

Begin private-runner planning as total project spend approaches **$35**, or the
forecast indicates it soon will. Assess capacity, isolation, costs and rollback under
the migration requirements below. Planning does not activate runners or change shared
infrastructure. Florin retains control of the account-wide Actions budget adjustment.

During normal lead passes, at most daily while CI is active, check actual account
usage, project-attributed cost and projected spend against the owner's CI budget
and remaining shared allowance. Include artifact/cache storage; moving compute
alone does not eliminate those charges. Use current [GitHub billing information](https://docs.github.com/en/billing/concepts/product-billing/github-actions),
not assumed prices or a repository-only allowance. Allow for billing lag and queued
work when forecasting; stop new paid hosted project jobs before the forecast would
exhaust the remaining project budget. Any increase beyond the conditional $50 ceiling
needs a new owner decision;
do not silently increase account spending limits. First remove redundant runs and
excess storage without weakening required checks. This is a lead responsibility,
not an installed billing monitor, automatic migration or account-wide spending cap.

A migration PR must record the chosen host, accountable owner, measured allocation,
existing-workload reserve and rollback. Read-only inventory must cover representative
busy periods, configured runner concurrency and existing resource commitments, not
just an idle snapshot. If spare capacity cannot be demonstrated, defer the move.

- Start with at most **one project job across both hosts**. Use a dedicated project
  identity, repository-scoped runner, unique routing label and workspace. Labels
  route work; they do not isolate it. Keep the five required check names and reviews.
- Enforce aggregate CPU, memory/swap, process and I/O limits; quota all project disk
  use including caches, container layers, temp files and logs. Preserve explicit
  memory, disk/inode and I/O headroom for existing jobs; bound network use if it is
  contended. Low priority or one runner alone does not guarantee this reserve.
- Contain the runner, runtime daemon and every job/service container under the same
  project resource budget. Verify cgroup ancestry and effective limits on that host;
  a host Docker socket can create containers outside a runner service's cgroup.
  Never expose that socket, privileged execution, other projects' credentials,
  workspaces or service access. Use a fresh isolated job environment; PR code must
  not persist into trusted governance/intake jobs. Prefer the host's proven isolation
  pattern; do not introduce an orchestrator just for this project.
- Record numeric limits and stop thresholds before enabling the runner. Validate
  them with a small bounded canary, including child/container containment, storage
  growth and cancellation cleanup, while checking existing workload health. Read
  the host's supported [resource controls](https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control.html)
  before choosing settings; do not apply a generic global service override.
- On pressure, an existing-workload regression or isolation failure, stop new project
  jobs, stop its active jobs if necessary, and verify descendants are gone. Revert
  workflow routing to hosted CI within the recorded budget, or pause project CI if
  that budget is exhausted. Never kill, throttle, restart or reconfigure other
  projects' runners to make space. Remove only owned disposable project storage.

The simulation covered bursty neighbours, escaped child containers, cache/log growth
and cancellation leftovers. It is planning evidence; host capacity and containment
remain untested until a migration is actually needed.

## Network access

The Mac's GlobalProtect session routed both PACE and ordinary internet through GT,
including default DNS. It was used only for the bounded read-only PACE preflight;
GitHub publishing paused until disconnection. The ordinary route returned to Wi-Fi.

T+ID's solved route uses OpenConnect 9.12 in the `tid-pace` Linux network namespace on
`factcheck-hetzner`. Default-deny rules allow only VPN portal/gateway control and
PACE SSH through its tunnel; DNS, other destinations/ports and IPv6 are blocked.
Host routing is unchanged and a dropped tunnel cannot fall back to direct PACE.
Local source: T+ID `docs/infrastructure/hetzner_primary_database.md`, section
“VPN and PACE access”, reviewed November 6. This is historical design evidence;
the live service and its isolation still need revalidation before course use.

On November 6, Florin [confirmed that he owns the gateway and approved course reuse](https://github.com/florinbrunner/python-test-anchoring/issues/29#issuecomment-6697942631).
The selected route is the existing confined gateway, with a distinct SSH control
session and course-project paths. T004 / Christopher's lane owns read-only route
and access verification before use; this decision does not claim a successful live
check or authorize a GPU launch. Do not restart its VPN, rewrite firewall/hosts, change global routes, repurpose
T+ID sessions or cancel other jobs. If unavailable, use a separately reviewed Mac
Linux VM/gateway or GT-supported split-tunnel profile. Per-application interface
binding alone does not establish protection for all traffic. Verify IPv4/IPv6,
DNS and tunnel-loss behavior; no generic GT-network exception or direct fallback.

## Compute and model choice

User approved replacing Qwen. Effective models are Llama 3.1-8B primary and
Mistral 7B-Instruct-v0.3 replication. Original proposal stays intact; amendment records
why the models changed before any project outputs. Both had historical T+ID serving
validation and cache presence was checked for this setup. A new environment must
still verify actual load, hardware compatibility, tokenizer/template and throughput.

Use one GPU at a time, target 40 and ceiling 60 GPU-hours inclusive of development,
model loading, failed jobs and replay. These are planning bounds, not blanket launch
authorization or a reserved allocation. Florin authorized the small development
pilot in O003; the lead bounds its first run to one GPU-hour on one GPU, operated by
Florin's Codex after T002/T004 pass and the run manifest records the cap.
T013 approves the separate evaluation budget. No paid APIs or extra subscription purchases.
Use Slurm batch jobs, bounded wall time and atomic checkpointed outputs; never hold
idle interactive GPUs. Do not copy T+ID's running service port or reuse its jobs.

New course environment/cache/output directories must be under a separately approved
project namespace. Existing caches may be read only under agreed access; never prune,
modify, upgrade or chmod shared assets. Transfer private source with a reviewed
bundle if that avoids placing GitHub credentials on PACE. No global pip installs.

A full proposed program is 3,180 calls including one full development pass and the
all-feedback panel, before extra trials/replays. Max output 13,025,280 tokens implies
roughly 18.1–36.2 output-only GPU-hours at the old unmeasured 100–200 tokens/s assumption.
The replacement models need a measured pilot; prefill/queues/startup are additional.

## Untrusted generated Python

Full collection/import/fixtures/execution are untrusted. Use disposable isolation,
no network, credentials, home/repo/model-cache/Docker-socket mounts or sibling runs;
expose only the current suite and one neutral-named implementation. Disable pytest
plugin autoload and untrusted configuration. Bound CPU, memory, processes, disk,
stdout and 10 s wall time; kill all children. Fresh environment for reference and each
bug/mutant prevents state leakage. Validate collection and trusted outer completion;
`exit(0)` is not evidence of passing tests. AST checks cannot guarantee safety.

No Apptainer/Singularity executable or matching module was found in the bounded
login preflight; this does not establish cluster-wide absence. Container availability
alone would not establish isolation anyway. T002 must verify the actual boundary or
move scoring to a disposable Linux VM. A default host-bound Apptainer process is not
an acceptable substitute. No untrusted suites execute in CI or on the Mac host.
