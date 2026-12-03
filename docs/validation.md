# Validation

- The default tests cover matching rules, input checks, and Excel output. Set `MODEL_CACHE_DIR` to also run four offline checks with the pinned Snowflake model.
- The controlled example suggests Physician → Doctor at 1.000 and skips Bank → RiverBank and Car → Vehicle. ORG → SOSA returns zero candidates. Its workbook displays an empty-review message, and the run JSON records all nine source classes.
- At the benchmark cutoff of 0.80, across 21 Conference ontology pairs, the top-five shortlist found 145 of 259 reference pairs with 33 non-reference suggestions (81.5% precision, 56.0% recall). V2-era artifacts under `outputs/runs/2026-11-30/` provide the comparison.
- The historical cutoff of 0.80 was selected using 14 authored cases. Those cases are development checks. Manual selection determines whether suggested classes are equivalent.

See the [README](../README.md#verify) for commands and [data provenance](../data/README.md) for benchmark inputs.
