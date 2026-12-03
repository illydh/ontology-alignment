"""Read class evidence, score candidate pairs, and record a run."""

from dataclasses import asdict, dataclass
from datetime import datetime
from difflib import SequenceMatcher
from functools import cache
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
import re
import unicodedata
from urllib.parse import unquote, urlsplit
from zoneinfo import ZoneInfo

import numpy as np
from rdflib import BNode, Graph, Literal, URIRef
from rdflib.namespace import OWL, RDF, RDFS, SKOS

from . import __version__

MODEL = "Snowflake/snowflake-arctic-embed-l-v2.0"
REVISION = "ac6544c8a46e00af67e330e85a9028c66b8cfd9a"
SCHEMA = 2
MODEL_CACHE = Path.home() / ".cache/ontology-alignment/models"
OUTPUT_ROOT = Path("outputs/runs")
RUN_TIMEZONE = ZoneInfo("America/Los_Angeles")
DEFAULT_TOP_K = 4
DEFAULT_MINIMUM = .75
MATCHING_SETTINGS = {"encoding": "symmetric_document", "scoring": "definition_first"}
OBO = "http://www.geneontology.org/formats/oboInOwl#"
LABELS = (SKOS.prefLabel, RDFS.label)
ALIASES = (SKOS.altLabel, URIRef(OBO + "hasExactSynonym"), URIRef(OBO + "hasRelatedSynonym"))
DEFINITIONS = (SKOS.definition, URIRef("http://purl.obolibrary.org/obo/IAO_0000115"), RDFS.comment)


@dataclass
class ClassRecord:
    iri: str
    namespace: str
    label: str
    aliases: list[str]
    definitions: list[str]
    parents: list[str]
    restrictions: list[str]
    equivalents: list[str]
    disjoints: list[str]
    deprecated: bool
    annotations: list[str]


def create_run_directory(root=OUTPUT_ROOT, label="alignment", now=None):
    now = (now or datetime.now(RUN_TIMEZONE)).astimezone(RUN_TIMEZONE)
    label = re.sub(r"[^a-zA-Z0-9_-]+", "-", label).strip("-") or "alignment"
    path = Path(root) / now.strftime("%Y-%m-%d") / f"{now:%H%M%S-%f}-{label}"
    path.mkdir(parents=True, exist_ok=False)
    return path


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def local_name(iri):
    return unquote(str(iri).rstrip("/#").rsplit("#", 1)[-1].rsplit("/", 1)[-1].rsplit(":", 1)[-1])


def normalize(text):
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    text = re.sub(r"([A-Z])([A-Z][a-z])", r"\1 \2", text)
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold()))


def literals(graph, subject, predicates):
    # Preserve predicate preference; prefer English, then untagged. Other languages
    # remain in annotations, rather than being mixed into an English model input.
    result = []
    for predicate in predicates:
        values = [v for v in graph.objects(subject, predicate) if isinstance(v, Literal)
                  and (not v.language or v.language.lower().split("-")[0] == "en")]
        values.sort(key=lambda v: (not bool(v.language), str(v)))
        result.extend(str(v).strip() for v in values if str(v).strip())
    return list(dict.fromkeys(result))


def describe_node(graph, node, depth=0):
    if node is None:
        return "[missing expression]"
    if isinstance(node, URIRef):
        labels = literals(graph, node, LABELS)
        return labels[0] if labels else normalize(local_name(node))
    if isinstance(node, Literal):
        return str(node)
    if depth >= 3:
        return "[nested expression]"
    if (node, RDF.first, None) in graph:
        items, seen = [], set()
        while isinstance(node, BNode) and node not in seen:
            seen.add(node)
            items.append(describe_node(graph, graph.value(node, RDF.first), depth + 1))
            node = graph.value(node, RDF.rest)
        return "(" + ", ".join(items) + ")"
    return "; ".join(sorted(f"{local_name(p)} {describe_node(graph, o, depth + 1)}"
                            for p, o in graph.predicate_objects(node)))


def extract(path, namespace):
    path = Path(path).resolve()
    if not urlsplit(namespace).scheme or not namespace.endswith(("#", "/", ":")):
        raise ValueError("Namespace must be an absolute URI ending in #, / or :")
    if path.suffix.lower() != ".ttl":
        raise ValueError("Inputs must be local .ttl files")
    graph = Graph()
    try:
        # Parse bytes with a fixed base: no imports or remote document loading.
        data = path.read_bytes()
        graph.parse(data=data, format="turtle", publicID=path.as_uri())
    except Exception as exc:
        raise ValueError(f"Cannot parse Turtle input {path.name}: {exc}") from exc
    declared = {s for kind in (OWL.Class, RDFS.Class) for s in graph.subjects(RDF.type, kind)
                if isinstance(s, URIRef) and s not in (OWL.Thing, OWL.Nothing)}
    owned = sorted(s for s in declared if str(s).startswith(namespace))
    if not owned:
        raise ValueError(f"No named classes found in namespace {namespace}")
    if len(owned) > 1000:
        raise ValueError("The baseline supports at most 1,000 classes per ontology")
    records = []
    for subject in owned:
        names = literals(graph, subject, LABELS)
        aliases = literals(graph, subject, ALIASES)
        parents = sorted(str(v) for v in graph.objects(subject, RDFS.subClassOf) if isinstance(v, URIRef))
        restrictions = sorted(describe_node(graph, v) for v in graph.objects(subject, RDFS.subClassOf)
                              if isinstance(v, BNode))
        def links(predicate):
            return sorted({str(v) for v in graph.objects(subject, predicate) if isinstance(v, URIRef)} |
                          {str(v) for v in graph.subjects(predicate, subject) if isinstance(v, URIRef)})
        records.append(ClassRecord(
            str(subject), namespace, names[0] if names else normalize(local_name(subject)),
            list(dict.fromkeys(names[1:] + aliases)), literals(graph, subject, DEFINITIONS),
            parents, restrictions, links(OWL.equivalentClass), links(OWL.disjointWith),
            any(v.toPython() is True for v in graph.objects(subject, OWL.deprecated) if isinstance(v, Literal)),
            sorted({f"{local_name(p)} [{o.language or 'untagged'}]: {o}" for p, o in graph.predicate_objects(subject)
                    if isinstance(o, Literal) and p in LABELS + ALIASES + DEFINITIONS})))
    meta = {"path": str(path), "namespace": namespace, "sha256": sha256(data).hexdigest(),
            "triples": len(graph), "class_count": len(records),
            "excluded_external_classes": len(declared) - len(owned),
            "imports_not_loaded": sorted(str(v) for v in graph.objects(None, OWL.imports))}
    return records, meta


def normalized_names(record):
    return {normalize(v) for v in [record.label, local_name(record.iri)] + record.aliases} - {""}


def name_score(left, right):
    if left & right:
        return 1.
    return max((SequenceMatcher(None, a, b, autojunk=False).ratio() for a in left for b in right), default=0.)


def load_model(model_cache_dir, *, local_only):
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(MODEL, revision=REVISION, cache_folder=str(model_cache_dir),
                               local_files_only=local_only, device="cpu", trust_remote_code=False)


class LocalEncoder:
    def __init__(self, model_cache_dir):
        try:
            self.model = load_model(model_cache_dir, local_only=True)
        except OSError as exc:
            raise ValueError("Local model unavailable. Run ontology-align setup-model first.") from exc
        self.max_tokens = self.model.max_seq_length

    def encode(self, texts):
        return self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False,
                                 convert_to_numpy=True, batch_size=4)

    def truncated(self, text):
        return len(self.model.tokenizer.encode(text, truncation=False)) > self.max_tokens


def setup_model(model_cache_dir):
    load_model(model_cache_dir, local_only=False)


def warnings_for(source, target):
    warnings = []
    if not source.definitions:
        warnings.append("Source definition missing")
    if not target.definitions:
        warnings.append("Target definition missing")
    if source.deprecated or target.deprecated:
        warnings.append("Deprecated class")
    return warnings


def _unit_vectors(encoder, texts):
    vectors = np.asarray(encoder.encode(texts))
    if vectors.ndim != 2 or len(vectors) != len(texts) or not np.isfinite(vectors).all():
        raise ValueError("Encoder returned invalid embeddings")
    return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)


def score_pair(lexical, name_semantic, definition):
    if definition is not None:
        return definition, "definition_similarity"
    if lexical == 1:
        return 1., "exact_name_without_two_definitions"
    return min(lexical, name_semantic), "name_similarity_without_two_definitions"


def rank_candidates(sources, targets, encoder, top_k=DEFAULT_TOP_K, minimum=DEFAULT_MINIMUM,
                    *, include_alternatives=False):
    if not 1 <= top_k <= 1000 or not 0 <= minimum <= 1:
        raise ValueError("top-k must be 1..1000; minimum must be 0..1")
    records = sources + targets
    names = [". ".join([c.label] + c.aliases[:8]) for c in records]
    definitions = [". ".join(c.definitions) for c in records]
    name_variants = [normalized_names(c) for c in records]
    truncated = cache(encoder.truncated)
    # Compare like with like. Names never enter the definition embeddings.
    name_vectors = _unit_vectors(encoder, names)
    described = [i for i, text in enumerate(definitions) if text]
    definition_vectors = dict(zip(described, _unit_vectors(encoder, [definitions[i] for i in described]))) if described else {}
    candidates = []
    for i, source in enumerate(sources):
        rows = []
        for j, target in enumerate(targets, start=len(sources)):
            if (source.iri == target.iri or target.iri in source.parents or source.iri in target.parents
                    or target.iri in source.disjoints or source.iri in target.disjoints):
                continue
            lexical = name_score(name_variants[i], name_variants[j])
            name_semantic = float(np.clip(name_vectors[i] @ name_vectors[j], 0, 1))
            definition = None
            if i in definition_vectors and j in definition_vectors:
                definition = float(np.clip(definition_vectors[i] @ definition_vectors[j], 0, 1))
            score, basis = score_pair(lexical, name_semantic, definition)
            if score < minimum and not include_alternatives:
                continue
            rows.append((j, {"source_iri": source.iri, "target_iri": target.iri,
                             "target_namespace": target.namespace, "score": score,
                             "name_score": lexical, "name_semantic_score": name_semantic,
                             "definition_score": definition, "score_basis": basis}))
        rows.sort(key=lambda item: (-item[1]["score"], item[1]["target_iri"]))
        if rows and rows[0][1]["score"] < minimum:
            continue
        for rank, (j, row) in enumerate(rows[:top_k], 1):
            warnings = warnings_for(source, records[j])
            if row["definition_score"] is None:
                warnings.append("Name-based candidate; equivalence needs review")
            if any(truncated(text) for text in (names[i], names[j], definitions[i], definitions[j]) if text):
                warnings.append("Model input truncated; inspect full evidence in run JSON")
            candidates.append(dict(row, rank=rank, warnings=warnings))
    return candidates


def build_run(source, lower, source_namespace, lower_namespace, encoder, *, top_k=DEFAULT_TOP_K, minimum=DEFAULT_MINIMUM):
    if source_namespace.startswith(lower_namespace) or lower_namespace.startswith(source_namespace):
        raise ValueError("Source and lower namespaces must be distinct and must not contain each other")
    sources, source_meta = extract(source, source_namespace)
    targets, lower_meta = extract(lower, lower_namespace)
    if source_meta["sha256"] == lower_meta["sha256"]:
        raise ValueError("Source and lower inputs must be distinct, including file copies")
    choices = rank_candidates(sources, targets, encoder, top_k, minimum, include_alternatives=True)
    candidates = [choice for choice in choices if choice["score"] >= minimum]
    alternatives = [choice for choice in choices if choice["score"] < minimum]
    packages = {p: version(p) for p in ("rdflib", "sentence-transformers", "openpyxl", "numpy", "torch")}
    payload = {"schema_version": SCHEMA, "tool_version": __version__, "direction": "source_to_lower", "source": source_meta,
               "lower": lower_meta, "settings": {"model": MODEL, "revision": REVISION,
               "top_k": top_k, "minimum": minimum, "device": "cpu",
               **MATCHING_SETTINGS, "packages": packages},
               "sources": [asdict(c) for c in sources], "targets": [asdict(c) for c in targets],
               "candidates": candidates, "alternatives": alternatives}
    return {"created_at": datetime.now(RUN_TIMEZONE).isoformat(), "payload": payload}
