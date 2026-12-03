# Ontology alignment

A local Python CLI that ranks possible duplicate classes between two OWL/RDF ontologies. It writes one Excel sheet for a reviewer to choose a lower-ontology class. Align presents candidate pairs in **source (upper) → lower** order. The [future Merge design](docs/merge-design.md) uses the upper IRI for redirected references and retains the lower IRI as an equivalent class.

## Setup

Python 3.11 or later is required.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[test]'
.venv/bin/ontology-align setup-model --model-cache-dir "$HOME/.cache/ontology-alignment/models"
```

The matcher uses `Snowflake/snowflake-arctic-embed-l-v2.0`, revision `ac6544c8a46e00af67e330e85a9028c66b8cfd9a`. Only model weights are cached. Ontologies are read from local Turtle files each run; imports are not fetched and embeddings are not persisted. Matching runs locally/offline after model setup. See the [official model card](https://huggingface.co/Snowflake/snowflake-arctic-embed-l-v2.0).

## Generate candidates

```sh
.venv/bin/ontology-align align \
  --source data/examples/org.ttl \
  --lower data/examples/sosa.ttl \
  --source-namespace 'http://www.w3.org/ns/org#' \
  --lower-namespace 'http://www.w3.org/ns/sosa/' \
  --label org-sosa
```

Runs share the dated `outputs/runs/YYYY-MM-DD/` tree. Directory names use Los Angeles local time and a run label, for example:

```text
outputs/runs/YYYY-MM-DD/HHMMSS-microseconds-org-sosa/
  candidates.xlsx
  run.json
```

The workbook has one `Candidates` sheet: ranked pairs first, then a manual-selection table with one row per source class. `final_classiri` and `final_label` start blank; `destination_namespace` is set to the lower namespace. A reviewer may enter any lower class URI, even if it was not ranked. No decision status, review validator, dropdown, or approval/export program is used. `run.json` holds evidence and run metadata, not an immutable review contract.

In the Merge design, `destination_namespace` is the namespace for newly minted class IRIs. Verified duplicates reuse an existing source IRI for redirected references.

## Ontology inputs

- Two distinct local Turtle files and explicit source/lower namespaces are required.
- Each file may contain 1–1,000 declared named `owl:Class` / `rdfs:Class` resources in its namespace.
- Namespace URIs must end in `#`, `/`, or `:` and cannot overlap.
- Imports are not downloaded, and ontology files are not changed.

## Matching

Both sides use the same unprompted Snowflake encoding.

1. Skip explicit direct subclass and disjoint pairs.
2. If both classes have definitions, use their definition similarity.
3. Otherwise, an exact normalized name or synonym scores 1. For fuzzy names, use the lower of character similarity and semantic similarity. Flag all name-based suggestions for manual review.

The default is five candidates per source class, with a minimum score of 0.80. Class extraction, ranking, and run metadata live in `core.py`. The pair-scoring rule is the small `score_pair` function, which can be checked without loading the model. The CLI handles file output, and the Excel writer uses the run record.

## Verify

```sh
.venv/bin/python -m pytest -q
MODEL_CACHE_DIR="$HOME/.cache/ontology-alignment/models" .venv/bin/python -m pytest -q
.venv/bin/python -m ontology_alignment.evaluate
```

The second command also exercises the cached model offline. The benchmark writes `benchmark.json` and reports precision and recall against the local Conference references. See [test-data provenance](data/README.md).

See [validation results](docs/validation.md) for expected outcomes. Earlier implementations are available through Git history.
