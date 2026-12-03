# Pipeline conventions

- Maintain one implementation per script. Edit the existing unversioned files and use Git to inspect earlier code.
- Write new results under `outputs/runs/YYYY-MM-DD/<time>-<label>/` using America/Los_Angeles time. Use `candidates.xlsx`, `run.json`, and `benchmark.json`.
- Raw official ontology snapshots keep their published filenames; record their checksums instead of renaming them on each pipeline change.
- Use `Snowflake/snowflake-arctic-embed-l-v2.0`. Cache model weights for offline reuse. Do not add an ontology or persistent embedding cache to this baseline.
- Excel review consists of manual selection fields below the candidates. Keep the destination namespace defaulted to the lower ontology. Do not add a review validator, approval workflow or merge implementation without a request.
- Keep the baseline small, explanations concise and documentation synchronized with the Obsidian project notes.
