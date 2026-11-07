# Third-party materials and access audit

Checked November 7, 2026 from the linked primary license files, dataset/model cards
and repository metadata. This is a provenance and operational-gate record; it does
not accept a license for a human or establish access to restricted weights. No
weights, model packages or bulk datasets were downloaded or redistributed here.
Repository course materials stay private under their existing restrictions.

## Dataset and code sources

| Material | Primary evidence | Disposition for this project |
| --- | --- | --- |
| EvalPlus implementation | [Apache-2.0 LICENSE](https://github.com/evalplus/evalplus/blob/26d6d00bb1fd0fa37f39c99d5290da67891d1c5e/LICENSE). | If adapting code, retain license/notices, identify modifications and cite Liu et al. No EvalPlus implementation was imported or run by this audit. A package's license does not automatically relicense its inputs. |
| MBPP underlying dataset | [Google Research Datasets MBPP card](https://huggingface.co/datasets/google-research-datasets/mbpp) states CC-BY-4.0; [original Google README](https://github.com/google-research/google-research/blob/0eebfd403ba438bfd14cb70b9b24a7745c997083/mbpp/README.md) identifies Austin et al., *Program Synthesis with Large Language Models* (2021). [CC-BY-4.0 terms](https://creativecommons.org/licenses/by/4.0/). | Credit source/creators, link the license and identify changes; preserve notices. The original README also identifies tasks 2/3/4 as few-shot prompts, so public-task contamination remains a limitation. Keep inspected IDs out of held-out selection regardless of upstream split labels. |
| MBPP+ release v0.2.0 | [Pinned release LICENSE](https://github.com/evalplus/mbppplus_release/blob/64fc4195b858a17cdfdb3324f0baf37939144e14/LICENSE) is Apache-2.0; [release](https://github.com/evalplus/mbppplus_release/releases/tag/v0.2.0) and [source loader](https://github.com/evalplus/evalplus/blob/26d6d00bb1fd0fa37f39c99d5290da67891d1c5e/evalplus/data/mbpp.py). | Preserve the release notice and underlying MBPP attribution together; do not infer that release metadata replaces upstream terms. T001 retains one source record, its release license and records this distinction. Curation records must identify original and modified fields. T008 adds no bulk data to Git. |
| BugsInPy framework/metadata | [Repository](https://github.com/soarsmu/BugsInPy/tree/11c5f1eea954a42132cfd06bf257766a7963e0fd) and [README](https://github.com/soarsmu/BugsInPy/blob/11c5f1eea954a42132cfd06bf257766a7963e0fd/README.md). GitHub returned no detected license; recursive tree inspection found no LICENSE/COPYING/NOTICE file at this revision. | Record as **license not established**, not MIT/Apache/public domain. A public repository/readable paper is not a redistribution grant. T017 must establish permission for any copied framework/metadata before reuse, or avoid copying it. No external contact is authorized by this audit. |
| Individual BugsInPy project bug/fix pairs | The original affected project's exact revision and LICENSE/NOTICE files, to be recorded per selected defect by T017. | Do not inherit a blanket BugsInPy license. Review original source and test terms individually, retain attribution and changes, and separate source-access permission from scientific preservation of a bug/fix pair. No project code was extracted in T008. Unresolved rights block redistribution of the affected material, without silently deleting the planned real-defect analysis. |

## Model identities, terms and access

| Model | Evidence and current project role | Required next gate |
| --- | --- | --- |
| `Qwen/Qwen2.5-Coder-7B-Instruct` | [Official card](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct) identifies Apache-2.0. It is historical proposal context only; current config prohibits Qwen. | No project download or run. License permissiveness does not reverse the owner's model decision. |
| `meta-llama/Llama-3.1-8B-Instruct` | Approved primary identity and revision are in [models.json](../../config/models.json). [Official card](https://huggingface.co/meta-llama/Llama-3.1-8B-Instruct); Meta's [Llama 3.1 Community License](https://github.com/meta-llama/llama-models/blob/0e0b8c519242d5833d8c11bffc1232b77ad7f301/models/llama3_1/LICENSE) and [Acceptable Use Policy](https://github.com/meta-llama/llama-models/blob/0e0b8c519242d5833d8c11bffc1232b77ad7f301/models/llama3_1/USE_POLICY.md). | The authorized operator must establish existing entitlement/acceptance and permitted use before loading weights. A cache or a teammate's entitlement does not prove yours. No human acceptance or access request was performed here. |
| `mistralai/Mistral-7B-Instruct-v0.3` | Approved replication identity. [Pinned official card](https://huggingface.co/mistralai/Mistral-7B-Instruct-v0.3/blob/c170c708c41dac9275d15a8fff4eca08d52bab71/README.md) identifies Apache-2.0 and v3 tokenizer support. | Verify actual weight/tokenizer revision and operator access in preflight, retaining required notices if distributing materials. Model-card retrieval alone does not test weight download or authorize GPU use. |

Llama uses custom terms. Its license includes conditions on distribution of materials
and derivatives, attribution/branding, and some distributed model derivatives; its
acceptable-use policy is incorporated into those terms. A separate additional
commercial clause addresses licensees above a stated user-scale threshold. Review
the exact terms for the actual use; this audit makes no blanket Apache/OSI claim,
entitlement claim or interpretation that researcher status removes conditions.
Do not redistribute model weights in this repository. Any future output/artifact
release needs its own material-specific review and does not inherit universal
permission from a model card.

The pinned Llama Hugging Face raw-card/license requests failed at transport in this
session. Public official-card content was readable through the web tool; license,
policy and model-card text were retrieved instead from Meta's own llama-models
repository. These establish the published terms, not byte-level equality with the
pinned cached model's documents. T004/T013 must verify the actual artifacts' terms
and revisions before use. No authentication workaround was attempted.

## Operational handoff

T001's source attribution correction is in PR #65; its two real human validations
remain mandatory. T008 establishes the published source terms and flags unresolved
access/redistribution checks; it does not grant them. T017 owns each selected
BugsInPy provenance decision. T004/T013 own actual operator/model/runtime checks.
If permission cannot be established, retain a no-go and seek an explicit scoped
owner decision; do not silently substitute data, omit a promised analysis or treat
silence as consent. Required source and attribution notices follow retained
materials into private grader artifacts as well as any later authorized release.

No third-party implementation code is added in this task. This audit and its
reference register were prepared with Codex assistance; humans retain responsibility
for understanding the evidence and revising any submission-facing prose.
