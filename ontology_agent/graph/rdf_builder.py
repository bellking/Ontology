from __future__ import annotations

from rdflib import Graph, Literal, RDF

from ontology_agent.extraction.models import CanonicalGraph
from ontology_agent.ontology import OA, add_literal_properties, build_reference_graph, uri_for


# CanonicalEntity.labels 값을 RDF class URI로 변환하는 표.
# 매핑 규칙에 새 label을 추가하면 이 표에도 class를 추가하는 것이 좋다.
LABEL_TO_CLASS = {
    "Asset": OA.Asset,
    "Tag": OA.Tag,
    "System": OA.System,
    "EquipmentClass": OA.EquipmentClass,
    "FailureMode": OA.FailureMode,
    "FailureMechanism": OA.FailureMechanism,
    "MaintenanceActivity": OA.MaintenanceActivity,
    "WorkOrder": OA.WorkOrder,
    "MeasurementPoint": OA.MeasurementPoint,
    "Document": OA.Document,
    "ExtractedFact": OA.ExtractedFact,
    "ReliabilityEvent": OA.ReliabilityEvent,
}


# CanonicalRelationship.relationship_type 값을 RDF property URI로 변환하는 표.
# Neo4j relationship type과 RDF predicate 이름을 같은 의미로 유지한다.
REL_TO_PROPERTY = {
    "HAS_TAG": OA.hasTag,
    "HAS_ASSET": OA.hasAsset,
    "PART_OF": OA.partOf,
    "CONNECTED_TO": OA.connectedTo,
    "HAS_EQUIPMENT_CLASS": OA.hasEquipmentClass,
    "HAS_FAILURE_MODE": OA.hasFailureMode,
    "CAUSED_BY_MECHANISM": OA.causedByMechanism,
    "MITIGATED_BY": OA.mitigatedBy,
    "MEASURED_BY": OA.measuredBy,
    "MENTIONED_IN": OA.mentionedIn,
    "EXTRACTED_FROM": OA.extractedFrom,
    "HAS_ACTION": OA.hasAction,
}


def canonical_to_rdf(canonical: CanonicalGraph, include_reference: bool = True) -> Graph:
    """CanonicalGraph를 RDF Graph로 변환한다.

    include_reference=True이면 core ontology class/property와 표준 alignment triple도
    함께 포함한다. 그래서 결과 Turtle 파일만으로도 instance와 schema를 같이 검토할 수 있다.
    """
    graph = build_reference_graph() if include_reference else Graph()
    graph.bind("oa", OA)

    for entity in canonical.entities:
        # entity_id를 안정적인 URI 조각으로 변환한다.
        subject = uri_for("entity", entity.entity_id)
        graph.add((subject, OA.entityId, Literal(entity.entity_id)))
        for label in entity.labels:
            # 알 수 없는 label은 ExtractedFact로 보수적으로 분류한다.
            graph.add((subject, RDF.type, LABEL_TO_CLASS.get(label, OA.ExtractedFact)))
        add_literal_properties(graph, subject, entity.properties)
        for source in entity.source_records:
            # provenance를 RDF에도 남겨 어느 원천 레코드에서 왔는지 추적한다.
            source_node = uri_for("source", f"{source.source_kind}:{source.source_id}:{source.external_id}")
            graph.add((source_node, RDF.type, OA.ExtractedFact))
            graph.add((source_node, OA.sourceKind, Literal(source.source_kind)))
            graph.add((source_node, OA.sourceId, Literal(source.source_id)))
            graph.add((source_node, OA.externalId, Literal(source.external_id)))
            graph.add((subject, OA.extractedFrom, source_node))

    for relationship in canonical.relationships:
        # 관계 타입이 등록되어 있지 않아도 OA namespace 아래 property로 표현한다.
        predicate = REL_TO_PROPERTY.get(relationship.relationship_type, OA[relationship.relationship_type])
        graph.add((uri_for("entity", relationship.start_id), predicate, uri_for("entity", relationship.end_id)))

    return graph
