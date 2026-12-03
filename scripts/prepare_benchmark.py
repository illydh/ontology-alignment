import argparse
from hashlib import sha256
import json
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from rdflib import Graph
from rdflib.compare import isomorphic

FILES = {"cmt": "cmt.owl", "conference": "Conference.owl", "confOf": "confOf.owl",
         "edas": "edas.owl", "ekaw": "ekaw.owl", "iasted": "iasted.owl", "sigkdd": "sigkdd.owl"}
ALIGN = "{http://knowledgeweb.semanticweb.org/heterogeneity/alignment}"
RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ontologies", type=Path, required=True)
    parser.add_argument("--references", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.output_dir.exists() and any(args.output_dir.iterdir()):
        parser.error("Use an empty output directory")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    data = {"dataset": "OAEI Conference public ra1", "source_page":
            "https://oaei.ontologymatching.org/2025/conference/index.html", "archives": {}, "ontologies": {}, "pairs": []}
    for key, path in (("conference.zip", args.ontologies), ("reference-alignment.zip", args.references)):
        data["archives"][key] = {"sha256": sha256(path.read_bytes()).hexdigest(),
            "url": "https://oaei.ontologymatching.org/2025/conference/data/" + key}
    with ZipFile(args.ontologies) as archive:
        for key, filename in FILES.items():
            original = archive.read(filename)
            graph = Graph().parse(data=original, format="xml")
            output = args.output_dir / (key + ".ttl")
            graph.serialize(output, format="turtle")
            if not isomorphic(graph, Graph().parse(output, format="turtle")):
                raise ValueError("Conversion changed graph: " + key)
            data["ontologies"][key] = {"file": output.name, "namespace": "http://" + key + "#",
                "original_member": filename, "original_sha256": sha256(original).hexdigest(),
                "ttl_sha256": sha256(output.read_bytes()).hexdigest(), "triples": len(graph), "isomorphic": True}
    with ZipFile(args.references) as archive:
        for filename in sorted(archive.namelist()):
            left, right = filename.removesuffix(".rdf").split("-")
            raw = archive.read(filename)
            root = ET.fromstring(raw)
            cells = []
            for cell in root.iter(ALIGN + "Cell"):
                if cell.findtext(ALIGN + "relation", "").strip() == "=":
                    cells.append([cell.find(ALIGN + "entity1").attrib[RDF + "resource"],
                                  cell.find(ALIGN + "entity2").attrib[RDF + "resource"]])
            data["pairs"].append({"source": left, "lower": right, "reference_member": filename,
                                  "reference_sha256": sha256(raw).hexdigest(), "equivalences": cells})
    (args.output_dir / "manifest.json").write_text(json.dumps(data, indent=2) + "\n")
    print(f"Prepared {len(FILES)} graph-verified Turtle files and {len(data['pairs'])} reference pairs")


if __name__ == "__main__":
    main()
