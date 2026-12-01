# Ontology alignment

A local Python CLI that ranks possible duplicate classes between two OWL/RDF ontologies. It writes one Excel sheet for a reviewer to choose a lower-ontology class. The tool does not approve or apply mappings. Mapping direction is **source URI → lower URI**; the destination namespace defaults to the lower ontology namespace.

## Setup

Python 3.11 or later is required.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[test]'
.venv/bin/ontology-align setup-model --model-cache-dir "$HOME/.cache/ontology-alignment/models"
```

Both Snowflake versions use `Snowflake/snowflake-arctic-embed-l-v2.0`, revision `ac6544c8a46e00af67e330e85a9028c66b8cfd9a`. Only model weights are cached. Ontologies are read from local Turtle files each run; imports are not fetched and embeddings are not persisted. Matching runs locally/offline after model setup. See the [official model card](https://huggingface.co/Snowflake/snowflake-arctic-embed-l-v2.0).

## Generate candidates

```sh
.venv/bin/ontology-align align \
  --source data/examples/org.ttl \
  --lower data/examples/sosa.ttl \
  --source-namespace 'http://www.w3.org/ns/org#' \
  --lower-namespace 'http://www.w3.org/ns/sosa/' \
  --label org-sosa
```

Runs share the dated `outputs/runs/YYYY-MM-DD/` tree. Directory names use Los Angeles local time and include the version and optional label. Output files carry the same version, for example:

```text
outputs/runs/YYYY-MM-DD/HHMMSS-microseconds-v2-org-sosa/
  candidates_v2.xlsx
  run_v2.json
```

The workbook has one `Candidates` sheet: ranked pairs first, then a manual-selection table with one row per source class. `final_classiri` and `final_label` start blank; `destination_namespace` is set to the lower namespace. A reviewer may enter any lower class URI, even if it was not ranked. No decision status, review validator, dropdown, or approval/export program is used. `run_vN.json` holds evidence and run metadata, not an immutable review contract.

## Ontology inputs

- Two distinct local Turtle files and explicit source/lower namespaces are required.
- Each file may contain 1–1,000 declared named `owl:Class` / `rdfs:Class` resources in its namespace.
- Namespace URIs must end in `#`, `/`, or `:` and cannot overlap.
- Imports are not downloaded, and ontology files are not changed.

## Snowflake v1 baseline

The current Snowflake baseline is version 1. Its modules (`cli_v1.py`, `core_v1.py`, `workbook_v1.py`, `evaluate_v1.py`, `paths_v1.py`) remain in source beside v2. Do not remove or archive this baseline. The older MiniLM prototype is unrelated legacy work under `archive/legacy_prebaseline/` and is excluded from v1/v2 numbering.

V1 uses the Snowflake model with query encoding for source text and document encoding for lower text. Its score is `0.40 × name similarity + 0.60 × semantic cosine`, with top five candidates and cutoff 0.65. It passed 17 tests (15 unit/workflow and two offline model checks).

V1 returned zero ORG → SOSA candidates for 9 source and 13 lower classes. A controlled example falsely matched the finance-bank / river-bank homonym at 0.762 and missed Physician → Doctor. On the public OAEI Conference `ra1` benchmark, v1 top five scored 39.6% precision, 57.1% recall, and 46.8% F1; top one scored 57.4%/55.6%/56.5%. The exact normalized-name baseline scored 88.0%/53.7%/66.7%. These are exploratory retrieval results, not official OAEI scores or human-reviewed accuracy. See [v1 validation](docs/validation_v1.md). V1 outputs remain under the same dated run tree: `outputs/runs/2026-11-30/180159-257359-v1-controlled/`, `outputs/runs/2026-11-30/180200-211732-v1-org-sosa/`, and `outputs/runs/2026-11-30/180015-921734-v1-benchmark/benchmark_v1.json`.

## Matching v2

V2 retains the same model and workbook, with no additional models, LLMs, or caches, but changes matching:

- Compare names separately from definitions using symmetric, unprompted document embeddings.
- If both classes have definitions, use definition cosine as the score; names cannot override the definition score.
- If either definition is missing, use score 1 for an exact normalized name/synonym match. Otherwise use the lower of character-name similarity and semantic name cosine, and warn that the suggestion is name-based.
- Exclude pairs with an explicit direct cross-ontology subclass or disjoint relationship.

V2 uses top five and minimum score 0.80; the v1 `--name-weight` option does not apply. The cutoff was chosen while checking 14 authored labeled regression cases (7 equivalents and 7 negative pairs), all handled as expected. This is a development set, not an independent held-out accuracy estimate. V1 on the same correctly labeled pairs retrieved 1 of 7 positives and returned false suggestions for 4 of 7 negatives.

In the original controlled fixtures, v2 retrieves Physician → Doctor at score 1, rejects Bank → RiverBank, and excludes Car → Vehicle due to an explicit subclass relation. This does not show that all matching errors are solved.

On OAEI Conference `ra1`, v2 top five scored 81.5% precision, 56.0% recall, and 66.4% F1; top one scored 84.3%/56.0%/67.3%. The exact-name baseline had 66.7% F1. The threshold was not tuned against the benchmark reference. V2 retrieved 3 fewer reference pairs in its top-five pool than v1, while reducing false suggestions from 226 to 33. These are exploratory retrieval results, not production or official OAEI accuracy. See [v2 validation](docs/validation_v2.md).

## Versioning and checks

Keep v1 and v2 modules side by side. Version workbook, run, and benchmark filenames (`candidates_vN.xlsx`, `run_vN.json`, `benchmark_vN.json`) in the same dated output tree. Update imports, package entry points, tests, scripts, and documentation together. Keep the prebaseline MiniLM prototype under `archive/legacy_prebaseline/`.

```sh
.venv/bin/python -m pytest -q
.venv/bin/python -m ontology_alignment.evaluate_v1
.venv/bin/python -m ontology_alignment.evaluate_v2
```

Across both versions, **41 tests pass** (35 unit/workflow and six offline real-model checks). Saved-workbook visual/layout checks passed; native Excel UI was not tested. Test-data provenance is in [data/README.md](data/README.md).
