from dataclasses import asdict, dataclass
from datetime import datetime
from .paths_v1 import PIPELINE_VERSION, RUN_TIMEZONE
from difflib import SequenceMatcher
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
import re
import unicodedata
from urllib.parse import unquote, urlsplit

import numpy as np
from rdflib import BNode, Graph, Literal, URIRef
from rdflib.namespace import OWL, RDF, RDFS, SKOS

__version__ = "1.0.0"

MODEL = "Snowflake/snowflake-arctic-embed-l-v2.0"
REVISION = "ac6544c8a46e00af67e330e85a9028c66b8cfd9a"
SCHEMA = 1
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
        graph.parse(data=path.read_bytes(), format="turtle", publicID=path.as_uri())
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
    meta = {"path": str(path), "namespace": namespace, "sha256": digest(path),
            "triples": len(graph), "class_count": len(records),
            "excluded_external_classes": len(declared) - len(owned),
            "imports_not_loaded": sorted(str(v) for v in graph.objects(None, OWL.imports))}
    return records, meta


def name_score(source, target):
    left = {normalize(v) for v in [source.label, local_name(source.iri)] + source.aliases} - {""}
    right = {normalize(v) for v in [target.label, local_name(target.iri)] + target.aliases} - {""}
    return max((SequenceMatcher(None, a, b, autojunk=False).ratio() for a in left for b in right), default=0.)


def semantic_text(record):
    # Labels first so the model's token limit cannot discard class identity.
    parts = [record.label] + record.aliases[:8] + record.definitions
    parts += ["Parent: " + normalize(local_name(p)) for p in record.parents]
    parts += record.restrictions
    return ". ".join(dict.fromkeys(parts))


class LocalEncoder:
    def __init__(self, model_cache_dir):
        from sentence_transformers import SentenceTransformer
        try:
            self.model = SentenceTransformer(MODEL, revision=REVISION, cache_folder=str(model_cache_dir),
                                             local_files_only=True, device="cpu", trust_remote_code=False)
        except OSError as exc:
            raise ValueError("Local model unavailable. Run ontology-align setup-model first.") from exc
        self.max_tokens = self.model.max_seq_length

    def encode_queries(self, texts):
        return self.model.encode(texts, prompt_name="query", normalize_embeddings=True,
                                 show_progress_bar=False, convert_to_numpy=True, batch_size=4)

    def encode_documents(self, texts):
        return self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False,
                                 convert_to_numpy=True, batch_size=4)

    def truncated(self, text, is_query=False):
        prefix = self.model.prompts.get("query", "") if is_query else ""
        return len(self.model.tokenizer.encode(prefix + text, truncation=False)) > self.max_tokens


def setup_model(model_cache_dir):
    from sentence_transformers import SentenceTransformer
    SentenceTransformer(MODEL, revision=REVISION, cache_folder=str(model_cache_dir),
                        local_files_only=False, device="cpu", trust_remote_code=False)


def warnings_for(source, target):
    warnings = []
    if not source.definitions:
        warnings.append("Source definition missing")
    if not target.definitions:
        warnings.append("Target definition missing")
    if target.iri in source.parents or source.iri in target.parents:
        warnings.append("Explicit subclass relation: check broader/narrower meaning")
    if target.iri in source.disjoints or source.iri in target.disjoints:
        warnings.append("Explicit disjointness: conflicts with equivalence")
    if source.deprecated or target.deprecated:
        warnings.append("Deprecated class")
    return warnings


def rank_candidates(sources, targets, encoder, top_k=5, minimum=.65, name_weight=.4):
    if not 1 <= top_k <= 1000 or not 0 <= minimum <= 1 or not 0 <= name_weight <= 1:
        raise ValueError("top-k must be 1..1000; minimum and name-weight must be 0..1")
    source_text = [semantic_text(s) for s in sources]
    target_text = [semantic_text(t) for t in targets]
    truncated_sources = [encoder.truncated(t, is_query=True) for t in source_text]
    truncated_targets = [encoder.truncated(t) for t in target_text]
    vectors = np.concatenate([encoder.encode_queries(source_text), encoder.encode_documents(target_text)])
    if vectors.ndim != 2 or len(vectors) != len(sources) + len(targets) or not np.isfinite(vectors).all():
        raise ValueError("Encoder returned invalid embeddings")
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    vectors = vectors / np.maximum(norms, 1e-12)
    semantic = vectors[:len(sources)] @ vectors[len(sources):].T
    candidates = []
    for i, source in enumerate(sources):
        rows = []
        for j, target in enumerate(targets):
            if source.iri == target.iri:
                continue
            lexical = name_score(source, target)
            meaning = float(np.clip(semantic[i, j], 0, 1))
            score = name_weight * lexical + (1 - name_weight) * meaning
            if score < minimum:
                continue
            warnings = warnings_for(source, target)
            if truncated_sources[i] or truncated_targets[j]:
                warnings.append("Model input truncated; inspect full evidence in run JSON")
            evidence = []
            if lexical == 1:
                evidence.append("Exact normalized name or synonym")
            if target.iri in source.equivalents or source.iri in target.equivalents:
                evidence.append("Asserted owl:equivalentClass")
            rows.append({"source_iri": source.iri, "target_iri": target.iri,
                         "target_namespace": target.namespace, "score": score,
                         "name_score": lexical, "semantic_score": meaning,
                         "evidence": evidence, "warnings": warnings})
        rows.sort(key=lambda row: (-row["score"], row["target_iri"]))
        candidates.extend(dict(row, rank=n) for n, row in enumerate(rows[:top_k], 1))
    return candidates


def build_run(source, lower, source_namespace, lower_namespace, encoder, *, top_k=5, minimum=.65, name_weight=.4):
    if source_namespace.startswith(lower_namespace) or lower_namespace.startswith(source_namespace):
        raise ValueError("Source and lower namespaces must be distinct and must not contain each other")
    sources, source_meta = extract(source, source_namespace)
    targets, lower_meta = extract(lower, lower_namespace)
    if source_meta["sha256"] == lower_meta["sha256"]:
        raise ValueError("Source and lower inputs must be distinct, including file copies")
    candidates = rank_candidates(sources, targets, encoder, top_k, minimum, name_weight)
    packages = {p: version(p) for p in ("rdflib", "sentence-transformers", "openpyxl", "numpy", "torch")}
    payload = {"schema_version": SCHEMA, "tool_version": __version__, "pipeline_version": PIPELINE_VERSION, "direction": "source_to_lower", "source": source_meta,
               "lower": lower_meta, "settings": {"model": MODEL, "revision": REVISION,
               "top_k": top_k, "minimum": minimum, "name_weight": name_weight,
               "semantic_weight": 1 - name_weight, "device": "cpu", "query_prompt": "query", "packages": packages},
               "sources": [asdict(c) for c in sources], "targets": [asdict(c) for c in targets],
               "candidates": candidates}
    return {"created_at": datetime.now(RUN_TIMEZONE).isoformat(), "payload": payload}


