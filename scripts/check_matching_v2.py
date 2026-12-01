"""Run labeled labeled regression cases through v1 and v2 without changing inputs."""

import json
from pathlib import Path

from ontology_alignment.core_v1 import ClassRecord, rank_candidates as rank_v1
from ontology_alignment.core_v2 import LocalEncoder, rank_candidates as rank_v2
from ontology_alignment.paths_v2 import MODEL_CACHE, create_run_directory


def class_record(iri, label, definition):
    return ClassRecord(iri, iri.rsplit("#", 1)[0] + "#", label, [], [definition] if definition else [], [], [], [], [], False, [])


def main():
    cases = json.loads(Path("tests/fixtures/matching_cases_v2.json").read_text())
    encoder = LocalEncoder(MODEL_CACHE)
    results = []
    for split, pairs in cases.items():
        for i, pair in enumerate(pairs):
            source = class_record("urn:source#" + pair["left"].replace(" ", "_"), pair["left"], pair["left_definition"])
            target = class_record("urn:lower#" + pair["right"].replace(" ", "_"), pair["right"], pair["right_definition"])
            v1 = rank_v1([source], [target], encoder)
            all_v2 = rank_v2([source], [target], encoder, minimum=0)
            v2 = [c for c in all_v2 if c["score"] >= .80]
            results.append({"split": split, **pair, "v1_retrieved": bool(v1), "v2_retrieved": bool(v2),
                            "v2_definition_score": all_v2[0]["definition_score"] if all_v2 else None})
    output = create_run_directory(label="labeled-cases") / "labeled_cases_v2.json"
    output.write_text(json.dumps({"minimum_selected_on": "labeled_regression_cases", "minimum": .80, "cases": results}, indent=2) + "\n")
    print(json.dumps({"output": str(output), "results": results}, indent=2))


if __name__ == "__main__":
    main()
