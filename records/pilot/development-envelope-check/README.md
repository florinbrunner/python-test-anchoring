# Prospective Mbpp/4 development package

The local package for `team18-pilot-82dce4c991b8` is ready for engineering review.
[The inventory](package.json) binds committed source `87571db8c9dc1029841bedf2c18fbcc69f389184`,
all 20 archive members and the 231,924-byte archive. The package was prepared twice
from that clean source commit and the pinned retained inputs; the archive, manifest,
owner template and manual script were byte-identical. The redundant reproduction
was then removed. These are local preparation checks, not remote or research results.

[The public inputs](inputs.json) contain only the allowed Mbpp/4 A/B bundles,
approved amended instructions, pinned public model metadata, environment identity
and policy intent. This readable record and [the inactive owner template](approval-template.json)
use two-space JSON for review. Applying the existing `canonical` serializer reproduces
the exact input/template bytes retained in the local package. No reference, witness,
hidden test or execution feedback enters generation. There are no new raw generated
suites, active approval records or response-policy freezes.

The local source archive and self-contained manual command are retained at primary
`.agent-state/T056/package/source.tar.gz` and
`.agent-state/T056/package/paste-in-pace.sh`. Florin owns this local custody; the
consumer is his lead/reviewer and, after an explicit decision, the existing manual
PACE route. Creation was November 16, 2026. Review and owner decision are the next
actions, with November 19 readiness and November 26 recovery targets. Delete this
reproducible preparation after a reviewed replacement supersedes it or after the
November 26 recovery disposition, once its consumer no longer needs it. Preserve
any future irreplaceable run evidence separately before deleting its only copy.
No new external storage is used.

To reproduce, use a clean checkout at the recorded source commit and the shared
project Python. The retained metadata must hash to the `upstream_metadata_sha256`
in the public inputs. The existing environment receipt below must hash to their
`environment_sha256`; both hashes were independently recomputed locally.

```sh
python -m scripts.pilot.followup --root "$PWD" \
  --upstream /Users/florinbrunner/Documents/CSE\ 8803/course-project/.agent-state/pilot-upstream-metadata/model-info.json \
  --environment "$PWD/records/compute/2026-11-12-standard-cpu-install/environment.json" \
  --output /absolute/path/to/fresh-reproduction \
  --response-envelope --run-id team18-pilot-82dce4c991b8
```

The source archive is built deterministically from reviewed committed source and
those exact local public inputs. Before accepting this PR, an independent reviewer
must reproduce its source, input and archive identities. The scanner checks only
fixed reviewed whole-record identities and exact structured digest fields/lines;
CI does not reproduce the ignored archive or establish human approval or timing.

The pending decision is explicit approval of this exact source/input/policy scope
and an additional inclusive reservation of 3,600 GPU seconds. The approved policy
is `raw-or-single-fence-v1`, bound to its unchanged proposal in the template. The
runtime will freeze it against the actual six-request tokenizer/rendered manifest
on PACE before backend construction, in original authorization and attempt evidence.
The scope remains Mbpp/4 A/B at seeds 11, 22 and 33 with the existing 8,192/4,096
context/output limits, one A100, 8 CPUs, 32 GiB and no requeue.

Known historical consumption is 412 initial seconds plus 293 seconds for job
7076654, or 705 known GPU seconds. No whole-project remaining balance, refund or
reuse of an old approval is claimed. All twelve historical invalid zeros and
original artifacts remain unchanged. This package does not depend on T011/T055,
new reference checks or their separate human reviews; the real two-human scientific
requirements and the Mbpp/429 oracle-before-use gate remain separate.

After the lead verifies the concrete human decision, it supplies the exact template
with `approved: true` and its original decision source as
`TEAM18_OWNER_APPROVAL_BASE64`. The single manual action is to paste the unchanged
contents of `paste-in-pace.sh` into the existing manual PACE terminal. Without that
variable the block fails before creating directories or invoking Slurm. It then
validates exact source/input/policy approval before recording a write-once run-bound
intent and one allocation. Reconcile uncertain submission against that same intent
and job; do not repeat the block or regenerate outputs. No SSH, remote probe,
installation, download, model/GPU launch or generated-Python execution was performed
in preparing this package. Codex prepared the engineering changes and this record;
humans must understand contributions and revise prose before coursework submission.
