from datetime import datetime, timezone
import json
from pathlib import Path
import socket

import numpy as np
from openpyxl import load_workbook
import pytest

from ontology_alignment import cli
from ontology_alignment.core import (MODEL, build_run, create_run_directory, digest, extract, name_score,
                                         normalize, normalized_names, rank_candidates, score_pair)
from ontology_alignment.evaluate import metrics
from ontology_alignment.workbook import write_workbook

FIXTURES = Path(__file__).parent / "fixtures"
SOURCE_NS = "https://example.org/source#"
LOWER_NS = "https://example.org/lower#"


class Encoder:
    def encode(self, texts):
        return np.array([[1., 0.] for _ in texts])

    def truncated(self, text):
        return False


def run_record(**kwargs):
    return build_run(FIXTURES / "source.ttl", FIXTURES / "lower.ttl", SOURCE_NS, LOWER_NS, Encoder(), **kwargs)


def test_scoped_extraction_and_missing_metadata():
    source, meta = extract(FIXTURES / "source.ttl", SOURCE_NS)
    assert len(source) == 5 and len({c.iri for c in source}) == 5
    unknown = next(c for c in source if c.iri.endswith("Unknown"))
    assert unknown.label == "unknown" and unknown.definitions == []
    assert meta["sha256"] == digest(FIXTURES / "source.ttl")


def test_annotations_external_classes_and_unfetched_imports(tmp_path, monkeypatch):
    path = tmp_path / "test.ttl"
    path.write_text('''@prefix owl: <http://www.w3.org/2002/07/owl#> .
        @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
        <urn:s:> a owl:Ontology; owl:imports <https://example.invalid/remote> .
        <urn:s:A> a owl:Class, rdfs:Class; rdfs:label "English"@en, "French"@fr, "Untagged" .
        <urn:external:B> a owl:Class .''')
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: pytest.fail("Unexpected network"))
    classes, meta = extract(path, "urn:s:")
    assert classes[0].label == "English"
    assert any("French" in a for a in classes[0].annotations)
    assert meta["excluded_external_classes"] == 1
    assert meta["imports_not_loaded"] == ["https://example.invalid/remote"]


@pytest.mark.parametrize("namespace", ["", "relative#", "https://example.org/absent#", "https://example.org/source"])
def test_invalid_namespace(namespace):
    with pytest.raises(ValueError):
        extract(FIXTURES / "source.ttl", namespace)


def test_invalid_turtle_and_oversize(tmp_path):
    path = tmp_path / "bad.ttl"
    path.write_text("this is not turtle")
    with pytest.raises(ValueError, match="Cannot parse"):
        extract(path, "urn:s:")
    path.write_text("\n".join(f"<urn:s:C{i}> a <http://www.w3.org/2002/07/owl#Class> ." for i in range(1001)))
    with pytest.raises(ValueError, match="1,000"):
        extract(path, "urn:s:")


def test_distinct_files_and_namespace_scope(tmp_path):
    path = tmp_path / "mixed.ttl"
    path.write_text('''<urn:s:A> a <http://www.w3.org/2002/07/owl#Class> .
                      <urn:t:A> a <http://www.w3.org/2002/07/owl#Class> .''')
    copied = tmp_path / "copy.ttl"
    copied.write_bytes(path.read_bytes())
    with pytest.raises(ValueError, match="file copies"):
        build_run(path, copied, "urn:s:", "urn:t:", Encoder())
    with pytest.raises(ValueError, match="contain"):
        build_run(path, copied, "urn:s:", "urn:s:nested:", Encoder())


def test_synonyms_and_explicit_context():
    assert normalize("XMLParser_FooBar") == "xml parser foo bar"
    source, _ = extract(FIXTURES / "source.ttl", SOURCE_NS)
    lower, _ = extract(FIXTURES / "lower.ttl", LOWER_NS)
    lower[0].aliases.append(source[0].label)
    assert name_score(normalized_names(source[0]), normalized_names(lower[0])) == 1
    car = next(c for c in source if c.iri.endswith("Car"))
    vehicle = next(c for c in lower if c.iri.endswith("Vehicle"))
    assert vehicle.iri in car.parents


def test_candidate_limits_direction_and_stability():
    before = [digest(FIXTURES / f) for f in ("source.ttl", "lower.ttl")]
    run = run_record(top_k=2, minimum=0)
    p = run["payload"]
    assert p["settings"]["model"] == MODEL
    assert len(p["candidates"]) == 10
    assert all(c["target_namespace"] == LOWER_NS for c in p["candidates"])
    assert p["candidates"] == run_record(top_k=2, minimum=0)["payload"]["candidates"]
    assert before == [digest(FIXTURES / f) for f in ("source.ttl", "lower.ttl")]
    for invalid in [dict(top_k=0), dict(minimum=1.1), dict(minimum=float("nan"))]:
        with pytest.raises(ValueError):
            run_record(**invalid)


def test_names_and_definitions_are_embedded_separately():
    class RecordingEncoder(Encoder):
        def __init__(self):
            self.calls = []

        def encode(self, texts):
            self.calls.append(len(texts))
            return super().encode(texts)

    encoder = RecordingEncoder()
    build_run(FIXTURES / "source.ttl", FIXTURES / "lower.ttl", SOURCE_NS, LOWER_NS, encoder)
    assert encoder.calls == [10, 8]


def test_workbook_lists_ranked_choices_under_matched_source_columns(tmp_path):
    run = run_record(top_k=2, minimum=0)
    payload = run["payload"]
    first, second = payload["sources"][:2]
    first["label"] = '=HYPERLINK("https://example.invalid","label")'
    payload["candidates"] = [
        c for c in payload["candidates"]
        if c["source_iri"] == first["iri"] or (c["source_iri"] == second["iri"] and c["rank"] == 1)
    ]
    path = tmp_path / "candidates.xlsx"
    write_workbook(run, path)
    wb = load_workbook(path)
    assert wb.sheetnames == ["Candidates"]
    sheet = wb.active
    assert sheet.max_column == 4 and sheet.freeze_panes == "C7"
    assert [sheet["C6"].value, sheet["D6"].value] == [first["label"], second["label"]]
    assert sheet["C6"].data_type == "s"
    assert [sheet["C7"].value, sheet["D7"].value] == [first["iri"], second["iri"]]
    assert [sheet["B9"].value, sheet["B15"].value] == ["Choice 1", "Choice 2"]
    ranked_iris = {record["iri"]: record["label"] for record in payload["targets"]}
    assert sheet["C9"].value == ranked_iris[payload["candidates"][0]["target_iri"]]
    assert sheet["C10"].value == payload["candidates"][0]["target_iri"]
    assert sheet["C11"].value == payload["candidates"][0]["score"]
    assert sheet["D15"].value is None
    row_labels = {row[0].value: row[0].row for row in sheet["B6:B24"]}
    assert all("definition" not in label.lower() for label in row_labels if label)
    for column in (3, 4):
        assert sheet.cell(row_labels["final_classiri"], column).value is None
        assert sheet.cell(row_labels["final_label"], column).value is None
        assert sheet.cell(row_labels["destination_namespace"], column).value == LOWER_NS
    assert row_labels["Final selection"] > row_labels["Choice 2"]
    assert not sheet.data_validations.dataValidation
    wb.close()


def test_workbook_shows_low_scores_only_for_sources_that_meet_cutoff(tmp_path):
    source = tmp_path / "source.ttl"
    lower = tmp_path / "lower.ttl"
    source.write_text(
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
        f"<{SOURCE_NS}Sensor> a owl:Class; owl:disjointWith <{LOWER_NS}Excluded> .\n"
        f"<{SOURCE_NS}Unrelated> a owl:Class .\n"
    )
    lower.write_text(
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
        + f'<{LOWER_NS}Excluded> a owl:Class; rdfs:label "Sensor" .\n'
        + "".join(f"<{LOWER_NS}{name}> a owl:Class .\n"
                  for name in ("Sensor", "Instrument", "Actuator", "PressureGauge", "Transducer", "Thermometer"))
    )
    run = build_run(source, lower, SOURCE_NS, LOWER_NS, Encoder())
    payload = run["payload"]
    assert [c["target_iri"] for c in payload["candidates"]] == [LOWER_NS + "Sensor"]
    assert [c["rank"] for c in payload["alternatives"]] == [2, 3, 4]
    assert all(c["source_iri"] == SOURCE_NS + "Sensor" and c["score"] < .75
               and c["target_iri"] != LOWER_NS + "Excluded"
               for c in payload["alternatives"])
    assert payload["candidates"] == rank_candidates(extract(source, SOURCE_NS)[0], extract(lower, LOWER_NS)[0], Encoder())

    path = tmp_path / "candidates.xlsx"
    write_workbook(run, path)
    wb = load_workbook(path)
    sheet = wb.active
    assert sheet.max_column == 3 and sheet["C7"].value == SOURCE_NS + "Sensor"
    assert "Below cutoff" not in sheet["C13"].value
    for choice in payload["alternatives"]:
        row = 9 + (choice["rank"] - 1) * 6
        assert sheet.cell(row, 2).value == f"Choice {choice['rank']}"
        assert sheet.cell(row + 1, 3).value == choice["target_iri"]
        assert sheet.cell(row + 4, 3).value.startswith("Below cutoff (0.75)")
        assert sheet.cell(row + 2, 3).fill.fgColor.rgb.endswith("FCE8E6")
    wb.close()


def test_workbook_with_no_candidates_shows_no_class_columns(tmp_path):
    run = run_record()
    run["payload"]["candidates"] = []
    path = tmp_path / "candidates.xlsx"
    write_workbook(run, path)
    wb = load_workbook(path)
    assert wb.active["B5"].value == "No candidate pairs pass the matching rules."
    assert wb.active.max_column == 2
    wb.close()


def test_dated_output_uses_local_date_and_preserves_existing(tmp_path):
    now = datetime(2026, 12, 1, 1, 2, 3, tzinfo=timezone.utc)
    path = create_run_directory(tmp_path, "sample", now)
    assert path.parent.name == "2026-11-30"
    assert path.name == "170203-000000-sample"
    with pytest.raises(FileExistsError):
        create_run_directory(tmp_path, "sample", now)


def test_cli_writes_workbook_and_run_record(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "LocalEncoder", lambda _: Encoder())
    assert cli.main(["align", "--source", str(FIXTURES / "source.ttl"), "--lower", str(FIXTURES / "lower.ttl"),
                        "--source-namespace", SOURCE_NS, "--lower-namespace", LOWER_NS,
                        "--output-root", str(tmp_path)]) == 0
    records = list(tmp_path.glob("*/*/run.json"))
    assert len(records) == 1
    assert {p.name for p in records[0].parent.iterdir()} == {"run.json", "candidates.xlsx", "inputs"}
    payload = json.loads(records[0].read_text())["payload"]
    assert payload["settings"]["model"] == MODEL
    assert payload["settings"]["minimum"] == .75 and payload["settings"]["top_k"] == 4
    for role in ("source", "lower"):
        snapshot = records[0].parent / payload[role]["snapshot"]
        assert snapshot.read_bytes() == (FIXTURES / f"{role}.ttl").read_bytes()
        assert payload[role]["snapshot"] == f"inputs/{role}.ttl"
    with pytest.raises(SystemExit):
        cli.main(["validate-review"])


def test_input_snapshots_keep_same_filename_in_separate_folders(tmp_path):
    inputs = []
    for role in ("source", "lower"):
        ontology = tmp_path / role / "ontology.ttl"
        ontology.parent.mkdir()
        ontology.write_bytes((FIXTURES / f"{role}.ttl").read_bytes())
        inputs.append(ontology)
    run = build_run(*inputs, SOURCE_NS, LOWER_NS, Encoder())
    output = tmp_path / "run"
    cli.save_input_snapshots(run, output)
    cli.save_input_snapshots(run, output)
    for role, original in zip(("source", "lower"), inputs):
        assert run["payload"][role]["snapshot"] == f"inputs/{role}/ontology.ttl"
        assert (output / run["payload"][role]["snapshot"]).read_bytes() == original.read_bytes()


def test_evaluation_counts_and_official_inputs():
    assert metrics({("a", "b"), ("a", "c")}, {("a", "b"), ("d", "e")})["precision"] == .5
    root = Path(__file__).parents[1] / "data/examples"
    org, _ = extract(root / "org.ttl", "http://www.w3.org/ns/org#")
    sosa, meta = extract(root / "sosa.ttl", "http://www.w3.org/ns/sosa/")
    assert len(org) == 9 and len(sosa) == 13 and meta["excluded_external_classes"] == 3


def test_definitions_override_misleading_identical_names():
    source = extract(FIXTURES / "source.ttl", SOURCE_NS)[0][0]
    target = extract(FIXTURES / "lower.ttl", LOWER_NS)[0][0]
    source.label = target.label = "Bank"
    source.definitions, target.definitions = ["Financial institution"], ["River land"]
    class MeaningEncoder(Encoder):
        def encode(self, texts):
            return np.array([[0., 1.] if t == "River land" else [1., 0.] for t in texts])
    assert rank_candidates([source], [target], MeaningEncoder()) == []


def test_matching_definitions_recover_different_names():
    source = extract(FIXTURES / "source.ttl", SOURCE_NS)[0][0]
    target = extract(FIXTURES / "lower.ttl", LOWER_NS)[0][0]
    source.label, target.label = "Physician", "Medical doctor"
    source.definitions = target.definitions = ["A medical professional who treats illness"]
    candidates = rank_candidates([source], [target], Encoder())
    assert len(candidates) == 1
    assert candidates[0]["definition_score"] == 1
    assert candidates[0]["score_basis"] == "definition_similarity"


@pytest.mark.parametrize("relation", ["parents", "disjoints"])
def test_explicit_conflict_blocks_matching_text(relation):
    source = extract(FIXTURES / "source.ttl", SOURCE_NS)[0][0]
    target = extract(FIXTURES / "lower.ttl", LOWER_NS)[0][0]
    source.definitions = target.definitions = ["Same words"]
    getattr(source, relation).append(target.iri)
    assert rank_candidates([source], [target], Encoder(), minimum=0) == []


def test_missing_definitions_stay_possible_but_explicitly_uncertain():
    source = extract(FIXTURES / "source.ttl", SOURCE_NS)[0][0]
    target = extract(FIXTURES / "lower.ttl", LOWER_NS)[0][0]
    source.label = target.label = "Bank"
    source.definitions = target.definitions = []
    candidate = rank_candidates([source], [target], Encoder())[0]
    assert candidate["definition_score"] is None
    assert any("equivalence needs review" in warning for warning in candidate["warnings"])


def test_score_pair_uses_definitions_then_exact_and_fuzzy_names():
    assert score_pair(1., 1., 0.) == (0., "definition_similarity")
    assert score_pair(1., .7, None) == (1., "exact_name_without_two_definitions")
    assert score_pair(.9, .8, None) == (.8, "name_similarity_without_two_definitions")


def test_truncation_checks_reuse_results_across_pairs():
    class RecordingEncoder(Encoder):
        def __init__(self):
            self.checked = []

        def truncated(self, text):
            self.checked.append(text)
            return False

    sources, _ = extract(FIXTURES / "source.ttl", SOURCE_NS)
    targets, _ = extract(FIXTURES / "lower.ttl", LOWER_NS)
    encoder = RecordingEncoder()
    assert rank_candidates(sources, targets, encoder, minimum=0)
    assert encoder.checked and len(encoder.checked) == len(set(encoder.checked))
