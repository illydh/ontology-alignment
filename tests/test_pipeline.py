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
from ontology_alignment.workbook import write_workbook, SELECTION_HEADERS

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


def test_workbook_has_only_candidates_and_bottom_selection(tmp_path):
    run = run_record(minimum=1)
    run["payload"]["sources"][0]["label"] = '=HYPERLINK("https://example.invalid","label")'
    path = tmp_path / "candidates.xlsx"
    write_workbook(run, path)
    wb = load_workbook(path)
    assert wb.sheetnames == ["Candidates"]
    sheet = wb.active
    assert not sheet.data_validations.dataValidation
    assert sheet["C7"].data_type == "s"
    table = sheet.tables["FinalSelection"]
    from openpyxl.utils.cell import range_boundaries
    _, first, _, last = range_boundaries(table.ref)
    assert first > 6 + len(run["payload"]["sources"])
    assert [sheet.cell(first, c).value for c in range(2, 7)] == SELECTION_HEADERS
    assert last - first == 5
    for row in range(first + 1, last + 1):
        assert sheet.cell(row, 4).value is None and sheet.cell(row, 5).value is None
        assert sheet.cell(row, 6).value == LOWER_NS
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
    assert {p.name for p in records[0].parent.iterdir()} == {"run.json", "candidates.xlsx"}
    assert json.loads(records[0].read_text())["payload"]["settings"]["model"] == "Snowflake/snowflake-arctic-embed-l-v2.0"
    with pytest.raises(SystemExit):
        cli.main(["validate-review"])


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
