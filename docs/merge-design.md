# Merge design for verified duplicate classes

Align ranks candidate pairs and records the reviewer's selection in Excel. In a selected pair, `source_iri` is the upper class IRI and `final_classiri` is the selected lower class IRI. The future Merge step applies the rules below after equivalence has been verified. A blank selection leaves the lower ontology as it is.

## Resolution rules

- Keep both IRIs. Keep the upper ontology and its class definitions intact. In the merged lower ontology, keep the lower class declaration and add `owl:equivalentClass` from the lower IRI to the existing upper IRI.
- Redirect eligible references in the lower ontology to the upper IRI. These include parent links from lower subclasses and references inside class restrictions. Distinct lower classes keep their own IRIs and definitions, with eligible references updated.
- Preserve the **lower → upper → base** hierarchy. Check the combined hierarchy and any axioms attached to the retained lower IRI. Hold a mapping for review if it would add an upper-to-lower parent link, introduce a subclass cycle, or change the meaning of the upper class through inherited restrictions or other axioms.
- Use `destination_namespace` for independently approved new classes. A verified duplicate uses the two existing IRIs.

## Turtle example

The prefixes below use illustrative IRIs. The upper ontology defines `cco:Camera` as a subclass of `cco:ImagingDevice`. Use these prefixes for both excerpts.

```turtle
@prefix cco:   <https://example.org/cco#> .
@prefix ocean: <https://example.org/ocean#> .
@prefix owl:   <http://www.w3.org/2002/07/owl#> .
@prefix rdfs:  <http://www.w3.org/2000/01/rdf-schema#> .
```

### Lower ontology before Merge

```turtle
ocean:Camera a owl:Class .
ocean:ReefCam a owl:Class ; rdfs:subClassOf ocean:Camera .
ocean:DeepCam a owl:Class ; rdfs:subClassOf ocean:Camera .
ocean:usesCamera a owl:ObjectProperty .
ocean:ReefSurvey a owl:Class ;
    rdfs:subClassOf [
        a owl:Restriction ;
        owl:onProperty ocean:usesCamera ;
        owl:someValuesFrom ocean:Camera
    ] .
```

### Merged lower ontology

```turtle
ocean:Camera a owl:Class ; owl:equivalentClass cco:Camera .
ocean:ReefCam a owl:Class ; rdfs:subClassOf cco:Camera .
ocean:DeepCam a owl:Class ; rdfs:subClassOf cco:Camera .
ocean:usesCamera a owl:ObjectProperty .
ocean:ReefSurvey a owl:Class ;
    rdfs:subClassOf [
        a owl:Restriction ;
        owl:onProperty ocean:usesCamera ;
        owl:someValuesFrom cco:Camera
    ] .
```
