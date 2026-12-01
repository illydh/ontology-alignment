# Snowflake v1 baseline

The Snowflake baseline previously labeled v2 is now designated **v1**, as requested. Its modules remain in `src/ontology_alignment/*_v1.py`, with version-specific imports and output filenames. Run it with `python -m ontology_alignment.cli_v1`; the default CLI selects the improved v2.

V1 uses the pinned Snowflake model, asymmetric query/document text embeddings, and `0.4 × name + 0.6 × semantic` ranking at cutoff 0.65. It has 17 retained tests. The controlled workbook suggested financial Bank → river Bank incorrectly (score 0.762) and missed Physician → Doctor. ORG → SOSA yielded no candidates.

Retained results:

- `outputs/runs/2026-11-30/180159-257359-v1-controlled/`
- `outputs/runs/2026-11-30/180200-211732-v1-org-sosa/`
- `outputs/runs/2026-11-30/180015-921734-v1-benchmark/benchmark_v1.json`

The public Conference ra1 benchmark contains 259 class reference pairs. V1 top-one retrieval produced 144 correct and 107 non-reference suggestions: precision 57.4%, recall 55.6%, F1 56.5%. Its up-to-five shortlist contained 148 correct and 226 non-reference pairs: precision 39.6%, recall 57.1%, F1 46.8%.

The older MiniLM prototype is separate legacy history in `archive/legacy_prebaseline`; it is not the retained Snowflake v1 baseline. Existing numerical results were preserved when version labels were corrected.
