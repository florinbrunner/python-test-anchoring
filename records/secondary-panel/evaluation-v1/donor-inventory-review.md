# Donor inventory for suitability review

This is T012 epoch 7's review inventory, not an approved matching inventory or final panel. It preserves the ten existing candidates byte for byte; no donor was generated, padded, shortened, assigned or selected using model outcomes. The [candidate record](donor-candidates-v1.json) contains the complete texts, provenance, original source bindings and empty suitability reviews.

## Retained source and identity

The inventory is adopted from the [retained T064 source](https://github.com/florinbrunner/python-test-anchoring/tree/ed1cfce66ec71c1fa9a291f1cece3fde1bfd0851/records/secondary-panel/evaluation-v1), which adopted the reviewed hundred-task/twelve-B2 packet. The exact candidate file and every UTF-8 body digest were recomputed; all four code bodies match the designated bug in their exact retained development source record. This verifies identity, not suitability, correctness or human acceptance. The original file's status and approval flags remain unchanged.

| Stable candidate ID | Origin | Exact UTF-8 body SHA256 | Suitability |
| --- | --- | --- | --- |
| `n:scene-01` | Original authored neutral prose | `sha256:b2d903a7b68670dee06f8c432305cf733aebc575efa389c6e950b8d9471234a7` | Unadjudicated here |
| `n:scene-02` | Original authored neutral prose | `sha256:3263add73dff612be0feddc3ff7a7b2b95e982d0e2b053dc874bdc1762817728` | Unadjudicated here |
| `n:scene-03` | Original authored neutral prose | `sha256:f8c494824acd3bcc3817a6d776d4368834741c09c8606e14f3212a914e839ea4` | Unadjudicated here |
| `n:scene-04` | Original authored neutral prose | `sha256:f7d3d3757abc5cf67f516f37debf95607852c322356c963e7e483ca5b6160a4b` | Unadjudicated here |
| `n:scene-05` | Original authored neutral prose | `sha256:c23eb0bc07c863b2ce0af86bb8ad9677025650d9e3ed5b5f988984f2e4e682c1` | Unadjudicated here |
| `n:scene-06` | Original authored neutral prose | `sha256:17e6a4cf224dfe3ed6e9b46979889de7dd743157c7c5f3e3fc8da0fc6e4cf910` | Unadjudicated here |
| `u:Mbpp/100:sha256:053e9cd38954633feec0e2aee4d15327e0e665823489820bcd7952c16f5a88a3` | Mbpp/100 development designated bug | `sha256:c310c3c6de9ca223095f3468e152ffa633fc427bd56708327d0f5a5325a754f8` | Unadjudicated here |
| `u:Mbpp/4:sha256:bf0d1b983fc2d74ddc81a5cdea832b9f0f0f4bfc166939ec5c9bbc56fb092ad9` | Mbpp/4 development designated bug | `sha256:1aab02958bdf122c0bcd2594b0855e54e46f97fd20bca941b7fd67af91cbbbed` | Unadjudicated here |
| `u:Mbpp/555:sha256:9294a74ac4f5ee4574bf275c6563a61923f92b685f22cbf79a1f59ba0ae992e1` | Mbpp/555 development designated bug | `sha256:45c7d4a2ebfffc72dc2e56a14138bb15a13c89eba0748b56eef4e1fcc0457c0b` | Unadjudicated here |
| `u:Mbpp/77:sha256:167ef679cfc5f085c5e0d4cc2e56dfadd224720dbab060a9d0f973673b1f746b` | Mbpp/77 development designated bug | `sha256:2a4f78186b30b90bfbd879cbe06a7fc63e6d8fbfd20001b504c1cfaa1970fec5` | Unadjudicated here |

## Target-specific exclusions and decisions

The provisional twelve targets, preserved in category/rank order, are: `Mbpp/135`, `Mbpp/268`, `Mbpp/271`, `Mbpp/101`, `Mbpp/128`, `Mbpp/138`, `Mbpp/108`, `Mbpp/116`, `Mbpp/118`, `Mbpp/131`, `Mbpp/223`, `Mbpp/256`. These are existing IDs only; no new candidate bodies or generation outputs were inspected for this inventory. The frozen category order and existing Mbpp/127 static exclusion remain unchanged. This inventory does not establish final eligibility of these twelve tasks.

The retained published candidate record contains no suitability verdicts or target approvals: all 120 candidate/target relationships are unadjudicated in this published inventory. The private review channel may contain decisions; the lead will reconcile those once the independent records are ready. This document does not assert that no private review exists. No semantic exclusion or unrelatedness is inferred merely from differing IDs. Actual reviewers must assess each intended target relationship before inventory adoption/matching:

- Unrelated code must not reveal the target algorithm, interface, domain-specific edge-case answer, reference, witness or hidden test. Existing development origin is necessary provenance, not proof of unrelatedness.
- Neutral prose must contain no code, task-solving guidance or correctness cues; scene descriptions still require genuine suitability review.
- Held-out evaluator bodies, references, witnesses, hidden tests and model responses are excluded as donor sources. Only the existing four development bugs and six authored prose bodies are in this inventory.
- Preserve rejected and unresolved relationships with reviewer rationale. Any new candidate text or padding requires an explicit new pre-output inventory version and review; do not silently edit this source inventory.

## Matching and handoff boundaries

After actual suitability decisions and inventory freeze, enumerate distinct unrelated pairs then distinct neutral pairs lexicographically under existing all-feedback-v1 methods. Reuse the first canonical donor at the single-block dose; use the existing counterbalancing formula for the three seeds and both block orders. Every isolated block and fully rendered prompt must have exact tokenizer equality and fit the frozen input/output context limits. Do not infer feasibility from character counts or this inventory's size.

No tokenizer measurements, assignment search, realized donor orders, successful matching, final reuse identities, runtime execution, model/GPU job or study freeze is supplied here. T066 qualification and T013 approval remain separate. The lead supplied the exact CPU bridge and matcher patches on PR #207. Their published patch digests were verified, and both production sources and matcher tests were initially adopted without modifying their bytes. The subsequent exact-head review required a CPU receipt-binding correction: each inventory and record is now hashed and strictly decoded from one captured UTF-8 JSON payload, embedded primary/B2 IDs must match the inventory, and measurement rows must cover exactly the intended task/condition/seed cells and provisional task/orders. Inert regressions reject mismatched IDs, duplicate/non-finite JSON and missing or duplicate cells, and verify that consumed payloads are not reread for receipt hashes. The prior CPU receipt retains its original scope and provenance; this correction supplies no new measurements. The CPU bridge test now uses a complete inert temporary packet instead of the unpublished hundred-task packet; the original measurement counts, allowlist, budget and fail-closed checks are preserved. Three additional metadata I/O tests cover duplicate JSON keys, exact byte limits and symlink/traversal refusal. The historical bridge README hunk is omitted because its complete retained packet base is not adopted here. Only the original bounded inert metadata I/O helpers were extracted to satisfy its missing import; no qualification or domain code was copied. The complete hundred-task/twelve-B2 packet and current retained CPU evidence must be reconciled before actual use. The original snapshot/access notes are historical, not a reason to repeat completed measurements. PACE authentication affects later measurements, not this static inventory.

Codex adopted the existing texts and produced this review index. Actual humans supply suitability decisions; agent verification supplies no human judgment.
