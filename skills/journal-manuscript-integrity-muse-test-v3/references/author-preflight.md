# Author preflight: facts, explanations and revision review

The Agent builds source mappings from the supplied materials. The scripts verify
the quoted locations and compare the supplied values. They do not autonomously
decide that two panels use the same cohort, or infer which replicate unit was
used in a statistical calculation.

## Facts input

`schema_version: 1`, `observations: []`, optional `author_checks: []`.
Supported fields: n, unit, time, dose, condition, statistical_test, replicate_unit.

```json
{
  "schema_version": 1,
  "observations": [
    {
      "observation_id": "fig1a-legend-n",
      "entity": "Fig1A/cohort1/control",
      "field": "n",
      "source": "legend",
      "value": 4,
      "evidence": {"file": "manuscript", "line": 10, "quote": "n=4 mice"}
    },
    {
      "observation_id": "fig1a-methods-n",
      "entity": "Fig1A/cohort1/control",
      "field": "n",
      "source": "methods",
      "value": 6,
      "evidence": {"file": "manuscript", "line": 21, "quote": "n=6 mice"}
    }
  ],
  "author_checks": [
    {
      "check_id": "replicate-definition",
      "title": "Please distinguish technical wells from independent experiments",
      "suggestion": "State the unit used in each statistical test and reconcile the legend.",
      "evidence": {"file": "manuscript", "line": 25, "quote": "technical repeats"}
    }
  ]
}
```

Replace example lines and quotes with verified source locations. Text line numbers
refer to the local extractor output (`manuscript.txt`), including DOCX tables in
original document order. Text quotes must occur at the exact line. File names
must be `manuscript` or a source filename listed in this case's input inventory.
XLSX/XLSM evidence can instead use `{"file":"data.xlsx","sheet":"Fig1","cell":"B3"}`;
the mapped value must equal that cached cell value.

The comparison is literal (case-insensitive for text), without implicit unit
conversion or aggregation. Planned n versus analyzed n, cohort-specific
conditions and different timepoints can legitimately differ; the report is a
request for reconciliation. One observation by itself does not establish
cross-material consistency. Keep comparison scope in the report.

`author_checks` are contextual review notes, not detector findings. Verify the
source text and label uncertainty; source-anchor validation does not prove a
scientific inference correct.

## Decision input

```json
{
  "schema_version": 1,
  "run_id": "RUN_ID_FROM_PREVIOUS_ISSUE_LEDGER",
  "decisions": [
    {
      "issue_id": "ISSUE_ID_FROM_LEDGER",
      "state": "fixed",
      "reason": "Corrected the analyzed sample count after checking exclusions.",
      "evidence": {"file": "manuscript", "line": 21, "quote": "n=4 mice"}
    }
  ]
}
```

States: open, deferred, explained, fixed. All require a reason; explained/fixed
also require verified source evidence. A fixed assertion that still triggers
the issue remains open. A missing issue is only resolved after the corresponding
recheck was adequate. Source-data negatives remain limited because the pinned
engine does not enumerate every skipped detector.

Use a new output directory for every revision. Review decisions preserve the
prior ledger and raw scan. Previous explanations carry forward only when the
evidence fingerprint is unchanged. Changed sources cannot be reviewed against
an old case; prepare a new revision case.

## Output interpretation

`REVISIONS_NEEDED`: pending author issues.
`INCOMPLETE`: no open issue recorded, but requested/material checks are missing
or limited. Neither state is a scientific verdict or a journal decision.

Missing source-data files, absent reference metadata inputs and unreviewed images
remain visible. The author may decide a track is not applicable to the article;
record that explanation in the review rather than treating an empty result as
proof of readiness.
