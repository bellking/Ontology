from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from rdflib import Graph, Literal, Namespace, RDF, RDFS, URIRef


# 프로젝트 내부 ontology namespace.
OA = Namespace("https://example.com/ontology-agent/core#")
# 실제 적용 시에는 고객사가 승인한 ISO 15926 reference data URI로 교체할 수 있다.
ISO15926 = Namespace("https://example.com/reference/iso15926#")
# ISO 14224 taxonomy와 failure/maintenance 개념을 정렬하기 위한 참조 namespace.
ISO14224 = Namespace("https://example.com/reference/iso14224#")
# CFIHOS tag/asset handover 개념을 정렬하기 위한 참조 namespace.
CFIHOS = Namespace("https://example.com/reference/cfihos#")


@dataclass(frozen=True)
class ClassDef:
    """RDF class 정의를 코드에서 간결하게 선언하기 위한 데이터 구조."""

    uri: URIRef
    label: str
    comment: str
    parent: URIRef | None = None


# Reliability/Maintenance Agent가 사용할 핵심 class 목록.
# 표준 원문을 복제하지 않고, 프로젝트 canonical model과 표준 개념을 느슨하게 정렬한다.
CORE_CLASSES: tuple[ClassDef, ...] = (
    ClassDef(OA.PhysicalObject, "Physical Object", "An object with physical existence, aligned to ISO 15926 Part 2 ideas."),
    ClassDef(OA.FunctionalObject, "Functional Object", "A functional role or system position fulfilled by physical assets."),
    ClassDef(OA.Asset, "Asset", "Maintainable equipment item synchronized from EAM or CFIHOS handover data.", OA.PhysicalObject),
    ClassDef(OA.Tag, "Engineering Tag", "Plant tag from P&ID, line list, instrument index, or CFIHOS tag register."),
    ClassDef(OA.System, "System", "Process, utility, package, or maintainable system boundary."),
    ClassDef(OA.EquipmentClass, "Equipment Class", "Reference class for pumps, vessels, exchangers, valves, instruments, and other equipment."),
    ClassDef(OA.FailureMode, "Failure Mode", "ISO 14224-style observed or credible failure mode."),
    ClassDef(OA.FailureMechanism, "Failure Mechanism", "Physical or chemical mechanism that causes degradation or failure."),
    ClassDef(OA.MaintenanceActivity, "Maintenance Activity", "Preventive, corrective, predictive, or inspection maintenance activity."),
    ClassDef(OA.WorkOrder, "Work Order", "EAM maintenance execution record."),
    ClassDef(OA.MeasurementPoint, "Measurement Point", "RTDB historian tag, sensor, lab tag, or calculated reliability signal."),
    ClassDef(OA.Document, "Document", "Datasheet, manual, inspection report, RCA report, or maintenance narrative."),
    ClassDef(OA.ExtractedFact, "Extracted Fact", "Fact extracted from structured or unstructured source data with provenance."),
    ClassDef(OA.ReliabilityEvent, "Reliability Event", "Failure, alarm, trip, abnormal condition, repair, or inspection finding."),
)


# 그래프에서 반복적으로 사용하는 relationship/property 목록.
PROPERTIES: tuple[tuple[URIRef, str], ...] = (
    (OA.hasTag, "has tag"),
    (OA.hasAsset, "has asset"),
    (OA.hasEquipmentClass, "has equipment class"),
    (OA.partOf, "part of"),
    (OA.connectedTo, "connected to"),
    (OA.hasFailureMode, "has failure mode"),
    (OA.causedByMechanism, "caused by mechanism"),
    (OA.mitigatedBy, "mitigated by"),
    (OA.hasAction, "has action"),
    (OA.measuredBy, "measured by"),
    (OA.mentionedIn, "mentioned in"),
    (OA.extractedFrom, "extracted from"),
    (OA.mappedToStandard, "mapped to standard"),
    (OA.hasCriticality, "has criticality"),
    (OA.hasSourceSystem, "has source system"),
)


def build_reference_graph() -> Graph:
    """Core ontology class/property와 표준 alignment를 RDF Graph로 만든다."""
    graph = Graph()
    # prefix를 바인딩하면 Turtle export가 사람이 읽기 쉬운 형태가 된다.
    graph.bind("oa", OA)
    graph.bind("iso15926", ISO15926)
    graph.bind("iso14224", ISO14224)
    graph.bind("cfihos", CFIHOS)
    graph.bind("rdfs", RDFS)

    for class_def in CORE_CLASSES:
        # 각 ClassDef를 RDF Schema class triple로 변환한다.
        graph.add((class_def.uri, RDF.type, RDFS.Class))
        graph.add((class_def.uri, RDFS.label, Literal(class_def.label)))
        graph.add((class_def.uri, RDFS.comment, Literal(class_def.comment)))
        if class_def.parent:
            # parent가 있으면 subclass 관계를 함께 선언한다.
            graph.add((class_def.uri, RDFS.subClassOf, class_def.parent))

    for prop, label in PROPERTIES:
        # 관계/속성은 RDF.Property로 선언해 RDF export에서 의미를 보존한다.
        graph.add((prop, RDF.type, RDF.Property))
        graph.add((prop, RDFS.label, Literal(label)))

    add_standard_alignment(graph)
    return graph


def add_standard_alignment(graph: Graph) -> None:
    """프로젝트 core class와 ISO/CFIHOS 참조 class의 정렬 관계를 추가한다."""
    alignments = (
        (OA.PhysicalObject, ISO15926.PART2_PossibleIndividual),
        (OA.Asset, CFIHOS.Asset),
        (OA.Tag, CFIHOS.Tag),
        (OA.EquipmentClass, ISO14224.EquipmentClass),
        (OA.FailureMode, ISO14224.FailureMode),
        (OA.MaintenanceActivity, ISO14224.MaintenanceActivity),
    )
    for local_class, reference_class in alignments:
        # mappedToStandard는 "이 프로젝트 class가 어떤 표준 개념에 대응되는가"를 나타낸다.
        graph.add((local_class, OA.mappedToStandard, reference_class))


def uri_for(kind: str, identifier: str) -> URIRef:
    """entity_id 같은 내부 식별자를 RDF URI로 변환한다."""
    # URI에 안전하지 않은 문자는 "_"로 치환한다.
    cleaned = "".join(ch if ch.isalnum() else "_" for ch in identifier.strip())
    return OA[f"{kind}/{cleaned}"]


def add_literal_properties(graph: Graph, subject: URIRef, values: dict[str, object]) -> None:
    """dict 속성을 RDF literal triple로 추가한다."""
    for key, value in values.items():
        if value is None or value == "":
            # 빈 값은 의미 없는 triple을 만들지 않기 위해 제외한다.
            continue
        graph.add((subject, OA[key], Literal(value)))


def add_type(graph: Graph, subject: URIRef, *classes: Iterable[URIRef]) -> None:
    """하나의 subject에 여러 RDF type을 추가한다."""
    for cls in classes:
        graph.add((subject, RDF.type, cls))
