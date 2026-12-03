# Saved experiment evidence

These four unchanged ZIPs accompany the reader-facing
[reproduction guide](../../../docs/operations/reproduction.md). They are ordinary
Git files, so a clone includes all evidence needed for the saved statistical replay.
They are private research materials; repository access remains required.

```sh
python3.12 scripts/reproduce/saved.py \
  --archives-dir records/reproduction/saved-evidence \
  --output-dir artifacts/replay --analyses-only
```

Run this from the repository root using Python 3.12. No GPU, API key, Docker or
package installation is required. Choose a new output directory for each replay.

| Archive | Evidence |
| --- | --- |
| `team18-reproduction-packet-e37baae7.zip` | Llama primary A/B, critical prompting, cap sensitivity and supporting analyses; also a separate historical Nemotron run |
| `Nemotron-100-task-private-replay.zip` | Fresh 600-response Nemotron A/B: 171 versus 134 detections |
| `Nemotron-context7-private-quarantined-replay.zip` | Preliminary 252-response seven-condition panel; all planned contrast intervals include zero |
| `Team-18-report-source-Nemotron-context7-v3.zip` | Paper source and reference-complexity analysis |

[The replay script](../../../scripts/reproduce/saved.py) pins and verifies the exact
SHA-256 of every archive before executing its trusted replay tools. Repository
checks also bind these exact bytes to the narrow artifact-size exception.
Raw generated tests remain inert; replay does not execute them or collect new responses.

The panel retains its original quarantine flags. Two independent human material
reviews are not established complete. Blinded reviewers must use the separate
materials-only package before viewing outcomes. Statistical replay supplies no
human validation. The guide documents differences in evidence depth across studies.
