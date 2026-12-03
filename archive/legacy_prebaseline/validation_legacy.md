# Initial validation — 2026-11-30

The pipeline is implemented and runnable locally. Matching does not make duplicate decisions. All shipped review rows remain Pending.

## Automated checks

35 tests passed on Python 3.12/macOS ARM64: 33 workflow/unit checks and two real-model integration checks. Integration tests blocked socket connections while loading the cached model and matching inputs. The test suite covers namespace boundaries, class limits, invalid Turtle, identical file copies, missing metadata, external classes, un-fetched imports, deterministic ranking, formula-like labels, input checksums, review edits, required reviewers and override notes, duplicate/missing source rows, source-label mismatches, metadata changes, sorting and export direction.

The generated workbooks also passed saved-font/layout checks, formula-error checks and worksheet XML-order checks. The four visible sheets in each sample were rendered and inspected. A disposable copy of the controlled workbook was edited to approve Physician → Doctor and reject the bank homonym; validation exported just that one approval while other rows stayed Pending. Neither shipped workbook was given test approvals. Native Microsoft Excel interaction was not exercised; dropdown definitions, named ranges, tables, frozen panes and persisted values were checked in the saved files. Workbooks are arranged for screen review rather than a printed packet.

## Unrelated real ontologies

ORG was the source and SOSA the lower target. The supplied namespace scopes yield 9 source classes and 13 lower classes; three external SOSA declarations were excluded. The default cutoff produced **zero candidates**. All nine source rows remain visible and editable; approved export contains no mappings.

Both source SHA-256 hashes still match the unchanged official snapshots listed in `data/README.md`. This is an unrelated-domain stress test, not a manually adjudicated claim that the ontologies share no concepts.

## Controlled examples

- Physician → Medical doctor was retrieved first with combined score 0.668 and semantic similarity 0.940, despite different names.
- Financial bank → river bank was also suggested, incorrectly, with combined score 0.805. Its exact label match contributes 0.4. This is a concrete failure case: a high similarity score cannot establish equivalence.
- Moon → oven was not retrieved at the default cutoff.
- The explicit car → vehicle subclass relation produces a broader/narrower warning when that pair is considered; direct disjointness is also flagged. Broader/narrower meaning without an explicit assertion is not reliably detected.

## OAEI Conference evaluation

Used all 21 downloadable public **ra1** pairs, filtered to 259 named-class reference equivalences across seven ontologies (491 classes, 458 without English/untagged definitions). Seven RDF/XML-to-Turtle conversions passed graph-isomorphism checks. Dataset attribution and hashes are in `data/README.md` and `data/benchmark/manifest.json`.

The model revision is `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. We retained the approved initial settings: top five, cutoff 0.65, 40% name / 60% semantic similarity. These settings were not tuned against the reference. Results below aggregate counts across pairs (micro averages).

| Method | Suggested pairs | Correct reference pairs | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Semantic/name candidates, up to five per source | 630 | 162 | 25.7% | 62.5% | 36.4% |
| First candidate per source, after cutoff | 352 | 153 | 43.5% | 59.1% | 50.1% |
| Exact normalized URI-name baseline | 158 | 139 | 88.0% | 53.7% | 66.7% |

Precision is the share of suggestions present in the reference. Recall is the share of reference pairs retrieved. The semantic shortlist finds more reference pairs but adds many non-reference suggestions, and the exact-name baseline has higher F1. Low-description benchmark classes expose a weakness of the initial combined score.

These are exploratory **candidate retrieval** results against public ra1. They are not official OAEI competition scores, human-reviewed approval precision, or a production accuracy claim. No matches were automatically accepted. The future merge function must remain gated on validated human decisions. Before adding automatic acceptance, improve the method and evaluate it on separately held-out, reviewed examples.

Detailed per-pair counts are saved in `outputs/runs/2026-11-30/164341-475553-legacy-prebaseline-benchmark/benchmark_legacy.json`. Example workbooks and their original run records are in `outputs/runs/2026-11-30/164726-865566-legacy-prebaseline-org-sosa/` and `outputs/runs/2026-11-30/164726-845464-legacy-prebaseline-controlled/`.
