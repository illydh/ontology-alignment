import argparse
from datetime import datetime
import json
from pathlib import Path

from .core_v2 import LocalEncoder, MODEL, REVISION, digest, extract, normalize, local_name, rank_candidates
from .paths_v2 import MODEL_CACHE, OUTPUT_ROOT, PIPELINE_VERSION, RUN_TIMEZONE, create_run_directory


def metrics(predicted, reference):
    tp = len(predicted & reference)
    precision = tp / len(predicted) if predicted else None
    recall = tp / len(reference) if reference else None
    f1 = 2 * tp / (len(predicted) + len(reference)) if predicted or reference else None
    return {"true_positive": tp, "false_positive": len(predicted - reference),
            "false_negative": len(reference - predicted), "predicted": len(predicted),
            "reference": len(reference), "precision": precision, "recall": recall, "f1": f1}


class EvaluationEncoder:
    # Reuse vectors within this benchmark process only. Nothing is saved to disk.
    def __init__(self, encoder):
        self.encoder, self.vectors = encoder, {}

    def _encode(self, texts, role):
        missing = list(dict.fromkeys(t for t in texts if (role, t) not in self.vectors))
        if missing:
            encode = self.encoder.encode_queries if role == "query" else self.encoder.encode_documents
            self.vectors.update(((role, t), v) for t, v in zip(missing, encode(missing)))
        return [self.vectors[(role, t)] for t in texts]

    def encode_queries(self, texts):
        return self._encode(texts, "query")

    def encode_documents(self, texts):
        return self._encode(texts, "document")

    def truncated(self, text, is_query=False):
        return self.encoder.truncated(text, is_query=is_query)


def evaluate(data_dir, encoder):
    manifest = json.loads((data_dir / "manifest.json").read_text())
    records = {}
    for name, entry in manifest["ontologies"].items():
        path = data_dir / entry["file"]
        if digest(path) != entry["ttl_sha256"]:
            raise ValueError("Benchmark input checksum changed: " + name)
        records[name], _ = extract(path, entry["namespace"])
    encoder = EvaluationEncoder(encoder)
    all_predictions = {key: set() for key in ("candidates_at_5", "top_1", "exact_name_baseline")}
    all_reference, results = set(), []
    for pair in manifest["pairs"]:
        source, lower = pair["source"], pair["lower"]
        left, right = records[source], records[lower]
        left_ids, right_ids = {c.iri for c in left}, {c.iri for c in right}
        reference = {(a, b) for a, b in pair["equivalences"] if a in left_ids and b in right_ids}
        candidates = rank_candidates(left, right, encoder)
        predictions = {"candidates_at_5": {(c["source_iri"], c["target_iri"]) for c in candidates},
                       "top_1": {(c["source_iri"], c["target_iri"]) for c in candidates if c["rank"] == 1},
                       "exact_name_baseline": {(a.iri, b.iri) for a in left for b in right
                           if normalize(local_name(a.iri)) == normalize(local_name(b.iri))}}
        key = source + "-" + lower
        results.append({"pair": key, **{name: metrics(pred, reference) for name, pred in predictions.items()}})
        all_reference.update((key, a, b) for a, b in reference)
        for name, pred in predictions.items():
            all_predictions[name].update((key, a, b) for a, b in pred)
    return {"pipeline_version": PIPELINE_VERSION, "evaluated_at": datetime.now(RUN_TIMEZONE).isoformat(), "dataset": manifest["dataset"],
            "reference": "Public ra1 class equivalences only; not official OAEI competition results",
            "settings": {"model": MODEL, "revision": REVISION, "top_k": 5, "minimum": .80, "scoring": "definition_first", "encoding": "symmetric_document"},
            "threshold_tuned_on_reference": False,
            "class_count": sum(map(len, records.values())),
            "classes_without_definitions": sum(not c.definitions for rs in records.values() for c in rs),
            "micro_average": {name: metrics(pred, all_reference) for name, pred in all_predictions.items()},
            "pairs": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/benchmark"))
    parser.add_argument("--model-cache-dir", type=Path, default=MODEL_CACHE)
    parser.add_argument("--output-root", type=Path, default=OUTPUT_ROOT)
    args = parser.parse_args()
    result = evaluate(args.data_dir, LocalEncoder(args.model_cache_dir))
    output = create_run_directory(args.output_root, "benchmark") / "benchmark_v2.json"
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"output": str(output), **result["micro_average"]}, indent=2))


if __name__ == "__main__":
    main()
