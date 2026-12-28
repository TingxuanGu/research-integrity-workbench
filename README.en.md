# Research Integrity Workbench

[中文](README.md) · [Roadmap](docs/ROADMAP.md)

A local-first workbench for manuscript preflight, post-publication evidence review and public research-data discovery. It is intended to support reproducible human review, not to classify misconduct or infer intent.

**Initial public snapshot (2026-12-28):** this repository contains a runnable public-file discovery utility and the project roadmap. Three separate local Codex skills have been developed and tested internally; their complete engines and dependencies are not shipped in this snapshot.

| Capability | Status |
| --- | --- |
| Public DOI/PMCID file discovery with Europe PMC, PMC AWS and BioStudies | Runnable here |
| Manuscript consistency, citation and revision review | Implemented locally, not bundled |
| Published-work image/panel and blot checks, whole-file SHA-256 comparison, statistics and limited RNG screening | Implemented locally, not bundled |
| Article-type-aware editorial and evidence review | Implemented locally, not bundled |
| Cross-paper numeric submatrix matching using an audited NoFake adapter | Planned; not deployed or validated |
| Persistent corpus and numeric fingerprint search | Planned; no global index |

The existing local post-publication engine passed 44/44 synthetic regression assertions after the discovery-module addition. This is a local regression result, not a clinical validation or comparative detector-accuracy estimate. It does not describe the count of tests in this repository.

## Quick start

Python 3.10+ standard library only; internet required for metadata discovery. No credentials needed.

```bash
mkdir -p results
python3 -B scripts/public_inventory.py PMC12909975 --out results/inventory.json
python3 -B -m unittest discover -s tests -v
```

Supply up to 20 exact public DOIs/PMCIDs. A new JSON inventory lists public metadata, provider, version, file size and candidate file links. No source file download, matrix comparison, upload, remote model call or automated allegation is performed. Status and coverage gaps are explicit. The same file in two repositories may be a mirror; ETag is not SHA-256. Check the applicable license and source before acquiring or reusing material. Unknown or missing data are not negative findings.

See [Chinese README](README.md) and [Roadmap](docs/ROADMAP.md) for the scope and source references. The initial release contains no third-party source, private materials or investigation outputs. A project license has not yet been selected; external data and third-party licenses remain independent.
