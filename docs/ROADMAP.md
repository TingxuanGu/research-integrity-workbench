# Development roadmap / 开发路线图

| Milestone | Scope | Acceptance criteria |
|---|---|---|
| M0 · Completed | Public file inventory and local non-regression | DOI/PMCID lookup, public files from PMC AWS and BioStudies, explicit unresolved input and no overwrite; local 44/44 synthetic regression |
| M1 · Candidate numerical engine | Pin [NoFake](https://github.com/LagouSage/NoFake) to a reviewed commit; isolate dependencies; adapt bounded local numeric scan and cross-axis checks | Synthetic known-copy, affine transform, shifted/reversed, partially edited, transposed arrays; unrelated negative pairs and legitimate shared sources; original coordinates, error values, search scope, provenance, no accidental input mutation; stratified recall and false-positive reporting; retain upstream notices |
| M2 · Pilot corpus | Begin with up to ~100 relevant open-access ESCC papers, public source tables, cited assay-specific repositories; metadata first, explicit size/access/license gates | Report paper-to-assay coverage, acquired/read/comparable/skipped/unavailable separately, file-level SHA-256 and versions; one documented-reuse control plus independent null and synthetic-copy tests; do not count shared public resources as independent experiments |
| M3 · Incremental fingerprint retrieval | Local exact file hashes and normalized numeric window fingerprints, preserving axes, units, missingness and coordinates; separate candidate retrieval from full-precision verification | Repeat M1/M2 cases at scale, measure missed matches, false leads, search time and storage; keep a test holdout; no use of common zeros/identifiers as positive evidence; version and coverage tracked |
| M4 · Integrated release | Accepted adapters, portable docs and configuration, licenses, tests, reproducible reports, versioned changes | No degradation of existing local detector coverage; input checksums unchanged; default no-network file analysis; verify clean checkout on supported environments before stating portability |

## Storage and publication boundary

Public metadata discovery is a separately requested network step. Acquisition must honor file-level license, credentials, access restrictions and data size. Data processing and source archives are local; keep `raw_data` read-only, `scripts` versioned, and `results/<run_id>` and `logs/<run_id>` separated. A complete paper-to-data record distinguishes generated data, disclosed reuse, cited-only sources and unresolved relationships, with a source passage for each association.

GitHub publishes reviewed code, configuration examples, synthetic tests, documentation, attribution and verified release notes, never private paths, unpublished manuscripts, credentials, personal data, actual audit reports or restricted materials. No automated public accusations. Matrix relationships are candidate observations for human review, not proof of misconduct.
