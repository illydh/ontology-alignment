# Matching v2 validation

V2 copies and improves the retained Snowflake v1 files. V1 remains runnable beside v2; it is not removed or archived on this update. Model weights and ontology inputs are unchanged. Both versions use `Snowflake/snowflake-arctic-embed-l-v2.0`, revision `ac6544c8a46e00af67e330e85a9028c66b8cfd9a`.

## Simple matching rules

1. Exclude pairs explicitly linked by direct `rdfs:subClassOf` or `owl:disjointWith` in either direction.
2. If both classes have definitions, compare those definitions directly with the same unprompted encoding on each side. The definition cosine is the score. Matching names cannot override conflicting definitions.
3. Otherwise retain exact normalized name/synonym matches as uncertain name-based candidates. For other names, score the minimum of character similarity and semantic name similarity, requiring both to support the suggestion.

The default cutoff is 0.80 and the limit remains five per source. The old name-weight option belongs to v1 and was removed from v2. Scores are ranking evidence, not equivalence probabilities. No extra model, LLM classification stage, ontology cache or review program was added.

## Regression and file checks

**41 tests pass** across both versions: 17 retained v1 tests and 24 v2 tests. Six checks use the real cached model with network sockets blocked. Other checks cover namespace scope, invalid inputs, unchanged input checksums, versioned commands/output paths, separate name/definition evidence, explicit structural exclusions, missing definitions, and the single-sheet workbook's blank final-selection fields with the lower namespace prefilled.

Fourteen authored labeled regression cases contain seven equivalent and seven non-equivalent pairs. V2 retrieves all seven duplicates and rejects all seven negative pairs. These cases were inspected while choosing the cutoff and are not an independent estimate of general accuracy. They include Physician/Doctor, Automobile/Car, Surgeon/Surgical physician, Bicycle/Pedal cycle, and bank/crane/mouse/record homonyms. The actual original fixture now retrieves Physician → Doctor with score 1.000 and rejects the bank homonym and explicit Car → Vehicle subclass pair.

Candidate workbooks were checked for saved layout/fonts, formula errors and worksheet XML order; their candidate and bottom-selection regions were rendered and inspected. Native Microsoft Excel interaction was not tested.

## OAEI comparison

All 21 public Conference ra1 pairs were evaluated against 259 class-only reference equivalences. The cutoff was chosen on authored cases, not optimized against OAEI references. Counts are micro-aggregated; absent reference pairs count as false positives for this evaluation.

| Method | Correct pairs | False positives | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| V1 first candidate | 144 | 107 | 57.4% | 55.6% | 56.5% |
| V2 first candidate | 145 | 27 | 84.3% | 56.0% | 67.3% |
| V1 up to five | 148 | 226 | 39.6% | 57.1% | 46.8% |
| V2 up to five | 145 | 33 | 81.5% | 56.0% | 66.4% |
| Exact normalized URI-name baseline | 139 | 19 | 88.0% | 53.7% | 66.7% |

The improved shortlist removes many false suggestions but loses three reference matches from the v1 up-to-five pool. V2 still misses 114 of 259 reference pairs and has 27 non-reference top-one suggestions. Similar or generic definitions and missing descriptive evidence remain limitations; the baseline does not prove logical equivalence. Manual final selection remains necessary. These are exploratory retrieval results, not official OAEI competition scores.

## Saved runs

- Improved controlled workbook: `outputs/runs/2026-11-30/184630-538646-v2-controlled/`
- ORG → SOSA: `outputs/runs/2026-11-30/184631-979210-v2-org-sosa/`, zero candidates, all nine source classes retained for manual selection.
- OAEI metrics: `outputs/runs/2026-11-30/184419-099303-v2-benchmark/benchmark_v2.json`
- Labeled comparisons: `outputs/runs/2026-11-30/184451-022399-v2-labeled-cases/labeled_cases_v2.json`

See `tests/fixtures/matching_cases_v2.json` and `scripts/check_matching_v2.py` for the authored cases. All outputs remain under the Los Angeles date/time run tree. The simpler bottom-of-sheet manual review and source → lower mapping direction are unchanged.
