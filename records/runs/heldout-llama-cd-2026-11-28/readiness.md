# Llama C/D readiness

The November 28 scope preserves 594 original C/D requests and reserves six
separate Mbpp/56 v2 replacements at seeds 11, 22, and 33 for both arms. Shard
99 in the parent stays held. The original 1,200-cell manifest, A/B release
records, and registered A/B replay remain in their original custody.

The original C/D allocations use a distinct version-4 timing freeze with the
existing full material and qualification references plus `cd_scope`,
`cd_approval`, and `cd_tokenizer_input` inside `frozen`. The separate successor
binds those three references and the parent-manifest, material, lineage, and
qualification references directly in its timing freeze. Each manifest uses its
own version-4 current review state. The successor's flag disposition needs
an eligible human and the exact qualified v2 material.

The C/D owner approval binds the native decision, the exact scope digest, the
version-2 inclusive budget, and the verified private PACE return under
`pace_preflight`. Each of the ten predecessor accounting records binds the
digest of its canonical scheduler row from that return, the exact retained
reservation, and the reported elapsed seconds. Those reservations contribute
36,000 GPU-seconds through the shared journal. The common budget starts with
zero additional prior seconds and caps the combined total at 64,800
GPU-seconds.

The owner authorized the same pinned tokenizer check on a local machine after
PACE jobs `7408272` and `7408388` ended without a tokenizer result. The reviewed
local receipt pins the original verifier, four tokenizer files, matching software,
and all five byte and token-vector matches. A local receipt is independently
checksum-bound in `pace_preflight.local_tokenizer`. In this path the verified
PACE return contains accounting alone and its checksum covers the canonical
accounting object. The failed PACE jobs remain in the audit history. The
original combined PACE receipt path remains valid.

Each allocation has a distinct checkout named
`evaluation-<run-id>-cd-allocation-<NN>` under the course checkouts directory.
Numbers 01–07 select the exact original C/D schedules and 08 selects the
six-request successor. Use the existing write-once startup job binding and
shared reservation lock. Directly bind `config/freeze/response-policy.json` and
the exact panel exclusion to its own generation authorization. The
affirmative compute preflight names T078 and the exact C/D scope digest.

Runtime activation requires an authenticated PACE return, current scheduler
and reservation verification, T078 authorization, and exact independent
review. This file records engineering requirements and contains no activation
record. Isolated assessment needs its separate execution authorization and
qualification for the retained material and image. It selects released C/D
cells explicitly, with 300 intended cells per arm across the parent and
successor. A secondary interaction requires complete dispositions under the
frozen rule.
