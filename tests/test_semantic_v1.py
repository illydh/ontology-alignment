"""Optional real-model checks. Set MODEL_CACHE_DIR after setup-model."""

import os
from pathlib import Path
import socket

import numpy as np
import pytest

from ontology_alignment.core_v1 import MODEL, LocalEncoder, build_run, digest


@pytest.fixture(scope="module")
def encoder():
    cache = os.environ.get("MODEL_CACHE_DIR")
    if not cache:
        pytest.skip("Set MODEL_CACHE_DIR for offline Snowflake tests")
    import sentence_transformers
    original = socket.socket.connect
    def deny(*args, **kwargs):
        raise AssertionError("Network attempted during offline matching")
    socket.socket.connect = deny
    try:
        yield LocalEncoder(Path(cache))
    finally:
        socket.socket.connect = original


def test_snowflake_prompt_and_local_embeddings(encoder):
    assert MODEL == "Snowflake/snowflake-arctic-embed-l-v2.0"
    assert encoder.model.prompts["query"]
    query = encoder.encode_queries(["A medical professional who treats illness."])
    docs = encoder.encode_documents(["A medical professional who treats illness.", "A heated chamber for baking food."])
    assert query.shape == (1, 1024) and docs.shape == (2, 1024)
    scores = query @ docs.T
    assert scores[0, 0] > scores[0, 1]
    assert np.isfinite(scores).all()


def test_real_unrelated_inputs_are_preserved(encoder):
    root = Path(__file__).parents[1] / "data/examples"
    source, lower = root / "org.ttl", root / "sosa.ttl"
    before = digest(source), digest(lower)
    run = build_run(source, lower, "http://www.w3.org/ns/org#", "http://www.w3.org/ns/sosa/", encoder)
    assert len(run["payload"]["sources"]) == 9 and len(run["payload"]["targets"]) == 13
    assert all(c["target_namespace"] == "http://www.w3.org/ns/sosa/" for c in run["payload"]["candidates"])
    assert before == (digest(source), digest(lower))
