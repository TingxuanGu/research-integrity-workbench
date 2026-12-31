# Research Integrity Workbench

[中文](README.md) · [Roadmap](docs/ROADMAP.md)

A local-first workbench for manuscript preflight, post-publication evidence review and public research-data discovery. It is intended to support reproducible human review, not to classify misconduct or infer intent.

**2026-12-31.** Choose the [Muse BF16 preflight skill](skills/journal-manuscript-integrity-muse-test-v3/SKILL.md) for confidential manuscripts or the separate online file inventory for published work. The full editorial and post-publication engines remain separate.

| Capability | Status |
| --- | --- |
| Public DOI/PMCID file discovery with Europe PMC, PMC AWS and BioStudies | Runnable here |
| Confidential preflight | BF16 Low review and targeted High review, experimental |
| Full manuscript consistency, citation and revision suite | Separate internal workflow |
| Published-work image/panel and blot checks, whole-file SHA-256 comparison, statistics and limited RNG screening | Implemented locally, not bundled |
| Article-type-aware editorial and evidence review | Implemented locally, not bundled |
| Cross-paper numeric submatrix matching using an audited NoFake adapter | Planned; not deployed or validated |
| Persistent corpus and numeric fingerprint search | Planned; no global index |

The existing local post-publication engine passed 44/44 synthetic regression assertions after the discovery-module addition. This is a local regression result, not a clinical validation or comparative detector-accuracy estimate. It does not describe the count of tests in this repository.

## Confidential manuscript preflight

[Setup and synthetic example](skills/journal-manuscript-integrity-muse-test-v3/references/setup.md) · [Privacy](skills/journal-manuscript-integrity-muse-test-v3/references/privacy.md) · [Third-party notices](skills/journal-manuscript-integrity-muse-test-v3/references/third-party-provenance.md)

Start with Python 3.12, Poppler and Tesseract with English data. Run `muse_doctor.py` and `muse_integration_test.py` locally. Inference requires a Linux server with an idle NVIDIA GPU reporting at least 70 GiB. The GPU index and Ollama paths are configurable. Rebuild older batches to bind them to their source files. Review every image and text excerpt before confirming transfer.

Prepare and preview short de-identified evidence packets locally. The offline checks require no GPU. Only when the data policy permits lab processing, configure a trusted SSH host and verify the preview. The explicit run command sends approved packets to that server. Low reviews all tasks. High independently rereads selected source packets without receiving Low answers. Review disagreements against original records locally. The skill does not invoke the online inventory.

Keep all real inputs, generated previews, logs and reports outside the repository. The tested server profile requires specific hardware, model weights and runtime settings. This repository does not distribute them. The synthetic demo checks routing and output handling. It cannot establish detection accuracy.

## Public inventory quick start

Python 3.10+ standard library only; internet required for metadata discovery. No credentials needed.

```bash
mkdir -p results
python3 -B scripts/public_inventory.py PMC12909975 --out results/inventory.json
python3 -B -m unittest discover -s tests -v
```

Supply up to 20 exact public DOIs/PMCIDs. A new JSON inventory lists public metadata, provider, version, file size and candidate file links. No source file download, matrix comparison, upload, remote model call or automated allegation is performed. Status and coverage gaps are explicit. The same file in two repositories may be a mirror; ETag is not SHA-256. Check the applicable license and source before acquiring or reusing material. Unknown or missing data are not negative findings.

See [Chinese README](README.md) and [Roadmap](docs/ROADMAP.md) for the scope and source references. A project license has not yet been selected. External data and third-party licenses remain independent.
