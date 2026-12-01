# Pipeline conventions

- Major changes create the next file iteration: `component_v1.py`, `component_v2.py`, etc. Small fixes stay in the current iteration.
- Keep previous versioned files in the project. Copy an affected file to the next `_vN` filename before making major changes; do not delete or move the previous version to an archive on a version update.
- Keep each version's imports and output filenames consistent so prior versions remain runnable. Update the default command entry point, current tests, documentation and generated metadata to the new version. Standard package/config filenames such as `__init__.py` and `pyproject.toml` retain their required names.
- All generated results belong under `outputs/runs/YYYY-MM-DD/<time>-vN-<label>/`, using America/Los_Angeles dates. Generated files carry `_vN`, for example `candidates_v2.xlsx` and `run_v2.json`.
- Raw official ontology snapshots keep their published filenames; record their checksums instead of renaming them on each pipeline change.
- Use `Snowflake/snowflake-arctic-embed-l-v2.0`. Cache model weights for offline reuse. Do not add an ontology or persistent embedding cache to this baseline.
- The retained Snowflake baseline is v1; the definition-first matching change is v2. The older MiniLM prototype is `archive/legacy_prebaseline` and is outside this numbering.
- Excel review consists of manual selection fields below the candidates. Keep the destination namespace defaulted to the lower ontology. Do not add a review validator, approval workflow or merge implementation without a request.
- Keep the baseline small, explanations concise and documentation synchronized with the Obsidian project notes.
