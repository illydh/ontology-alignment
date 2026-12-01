# Test data

## W3C snapshots

Downloaded 2026-11-30, retained unchanged:

| File | Official download | Native classes | SHA-256 |
| --- | --- | ---: | --- |
| org.ttl | https://www.w3.org/ns/org.ttl | 9 | 3e01f89a17475a88f8b1606ca0fae04800d34dbbf93adc6db12dc30929848729 |
| sosa.ttl | https://www.w3.org/ns/sosa/sosa.ttl | 13 | c70b0d1c843c0047e4c98e0a89392e46a05752ff6365bda7f7f55303905a0392 |

ORG describes organizational structures; SOSA describes sensors, observations, sampling and actuators. Their distinct subject areas make them a useful unrelated-input stress test. This choice does not establish a complete human-verified empty alignment.

- ORG documentation: https://www.w3.org/TR/vocab-org/ . The snapshot declares the PDDL 1.0 license: http://www.opendatacommons.org/licenses/pddl/1.0/ .
- SOSA documentation: https://www.w3.org/TR/vocab-ssn/ . The snapshot declares W3C software/document and OGC software licenses: http://www.w3.org/Consortium/Legal/2015/copyright-software-and-document and http://www.opengeospatial.org/ogc/Software .

Original copyright, author and license statements remain in the files. SOSA also declares three external classes, which are excluded by the supplied SOSA namespace.

## OAEI Conference

The `benchmark` folder contains seven Turtle conversions and a manifest with the 21 public **ra1** reference alignments from the [OAEI 2025 Conference page](https://oaei.ontologymatching.org/2025/conference/index.html). These are the downloadable public ra1 data, not the blind rar2 competition evaluation. Both ends of each reference equivalence are filtered to scoped named classes during evaluation; property correspondences are excluded.

The manifest preserves archive URLs and hashes, original member names and hashes, converted Turtle hashes, and reference correspondences. Every RDF/XML-to-Turtle conversion was checked for graph isomorphism. Source graphs retain their metadata; these research data are attributed to their original authors and are not relicensed by this project.

Dataset citation requested by OAEI: Ondřej Zamazal and Vojtěch Svátek, *The Ten-Year OntoFarm and its Fertilization within the Onto-Sphere*, Web Semantics 43, 46–53 (2017).

To reproduce conversion, download `conference.zip` and `reference-alignment.zip` from the official page, then run:

```sh
.venv/bin/python scripts/prepare_benchmark_v1.py \
  --ontologies /path/to/conference.zip \
  --references /path/to/reference-alignment.zip \
  --output-dir /path/to/new-empty-directory
```

The fixtures under `tests/fixtures` are small authored examples for workflow checks: a medical synonym, a financial/river-bank homonym, a car/vehicle subclass relation, sparse descriptions and an unrelated moon/oven pair.
