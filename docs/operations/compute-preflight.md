# Read-only PACE preflight — November6,2026

Performed from the Mac through the user's authenticated GT VPN and `pace-ice`
control session. Commands were metadata/listing only: hostname, sinfo, squeue,
sacctmgr, selected cache directory listings/stat and installed distribution metadata.
No Slurm submission, model load, download, inference, package install, shared-file
write, environment activation or service change occurred.

| Observation | Evidence / limitation |
|---|---|
|Login|login-ice-gnr-2.pace.gatech.edu; accountfbrunner3|
|Slurm association|accountcoc; QoScoc-ice|
|GPU partition|coc-gpu up;16h limit; L40S, A10040/80GB, A40 and other types listed|
|Queue|No fbrunner3 jobs shown at observation; this is not a future capacity guarantee|
|Primary cached revision|meta-llama/Llama-3.1-8B-Instruct at0e9e39f249a16976918f6564b8830bc894c89659|
|Llama files|config and tokenizer.json;4 safetensor files16,060,556,376bytes; no broken observed weight links|
|Secondary cached revision|mistralai/Mistral-7B-Instruct-v0.3 atc170c708c41dac9275d15a8fff4eca08d52bab71|
|Mistral files|config/params, native tokenizer.model.v3, consolidated.safetensors14,496,078,512bytes; no tokenizer.json|
|Historical inference environment|vLLM0.31.0, Torch2.13.0, transformers5.17.0 distribution metadata; no import/load test|
|Sandbox|No matching command/module surfaced by bounded check; safety still unresolved|

Observed T+ID root: `/storage/ice1/6/2/fbrunner3/tid-lab`; environment
`venvs/vllm-0.31.0`; models under `cache/huggingface/hub`. These are existing assets
owned by another project, not writable destinations for course work.

Next T004 records a course-specific directory, current quota, job policy, approved
pilot cap, model/license/access checks for each teammate, and environment construction.
Native Mistral weights/tokenizer require matching loader settings; do not assume the
HF tokenizer.json path. Hash files and lock the actual environment before evaluation.
Cache presence and prior serving evidence do not prove present runtime feasibility.
A documented no-go is an acceptable preflight result and does not authorize a job.
