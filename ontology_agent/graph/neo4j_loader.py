from __future__ import annotations

from typing import Iterable

from ontology_agent.config import Neo4jSettings
from ontology_agent.extraction.models import CanonicalEntity, CanonicalGraph, CanonicalRelationship


def build_cypher_batches(graph: CanonicalGraph) -> list[tuple[str, dict[str, object]]]:
    """CanonicalGraph를 Neo4j 실행용 Cypher/parameter 배치로 변환한다."""
    batches: list[tuple[str, dict[str, object]]] = []
    # 먼저 노드를 생성해야 뒤에서 관계 MATCH가 성공한다.
    for entity in graph.entities:
        batches.append(_entity_cypher(entity))
    for relationship in graph.relationships:
        batches.append(_relationship_cypher(relationship))
    return batches


def load_to_neo4j(graph: CanonicalGraph, settings: Neo4jSettings | None = None) -> None:
    """CanonicalGraph를 실제 Neo4j 데이터베이스에 적재한다."""
    # neo4j 패키지는 실제 DB 적재시에만 필요하므로 지연 import한다.
    from neo4j.exceptions import ClientError, ServiceUnavailable
    from neo4j import GraphDatabase

    settings = settings or Neo4jSettings.from_env()
    driver = GraphDatabase.driver(settings.uri, auth=(settings.user, settings.password))
    try:
        with driver.session(database=settings.database) as session:
            # entity_id 유니크 제약을 먼저 만들어 MERGE 성능과 중복 방지를 확보한다.
            session.execute_write(_create_constraints)
            for cypher, params in build_cypher_batches(graph):
                # Cypher 문자열과 parameter를 분리해 injection 위험과 escaping 문제를 줄인다.
                session.execute_write(lambda tx: tx.run(cypher, **params).consume())
    except ServiceUnavailable as exc:
        raise RuntimeError(
            f"Neo4j에 접속할 수 없습니다. uri={settings.uri}, database={settings.database}. "
            "Neo4j 서버가 실행 중인지, bolt port(기본 7687)가 열려 있는지 확인하세요."
        ) from exc
    except ClientError as exc:
        if "DatabaseNotFound" in str(exc) or "Database name" in str(exc):
            raise RuntimeError(
                f"Neo4j database '{settings.database}'가 존재하지 않습니다. "
                "NEO4J_DATABASE를 실제 존재하는 database로 바꾸거나 Neo4j에서 database를 생성하세요."
            ) from exc
        raise
    finally:
        # 드라이버 리소스는 성공/실패와 관계없이 반드시 닫는다.
        driver.close()


def _create_constraints(tx) -> None:
    """OntologyEntity.entity_id에 유니크 제약을 생성한다."""
    tx.run("CREATE CONSTRAINT ontology_entity_id IF NOT EXISTS FOR (n:OntologyEntity) REQUIRE n.entity_id IS UNIQUE").consume()


def _entity_cypher(entity: CanonicalEntity) -> tuple[str, dict[str, object]]:
    """하나의 CanonicalEntity를 노드 MERGE Cypher로 변환한다."""
    # Neo4j label은 parameter로 바인딩할 수 없으므로 안전한 문자열로 정제한다.
    labels = ":".join(_safe_label(label) for label in ["OntologyEntity", *entity.labels])
    cypher = f"MERGE (n:{labels} {{entity_id: $entity_id}}) SET n += $properties"
    return cypher, {"entity_id": entity.entity_id, "properties": entity.properties}


def _relationship_cypher(relationship: CanonicalRelationship) -> tuple[str, dict[str, object]]:
    """하나의 CanonicalRelationship을 관계 MERGE Cypher로 변환한다."""
    rel_type = _safe_label(relationship.relationship_type)
    cypher = (
        "MATCH (a:OntologyEntity {entity_id: $start_id}) "
        "MATCH (b:OntologyEntity {entity_id: $end_id}) "
        f"MERGE (a)-[r:{rel_type}]->(b) SET r += $properties"
    )
    return cypher, {
        "start_id": relationship.start_id,
        "end_id": relationship.end_id,
        "properties": relationship.properties,
    }


def _safe_label(value: str) -> str:
    """Neo4j label/type에 안전하지 않은 문자를 "_"로 치환한다."""
    cleaned = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in value)
    if not cleaned:
        raise ValueError("Neo4j label/type은 비어 있을 수 없습니다.")
    return cleaned


def format_cypher_preview(batches: Iterable[tuple[str, dict[str, object]]], limit: int = 10) -> str:
    """생성된 Cypher 배치 일부를 사람이 읽기 쉬운 미리보기 문자열로 만든다."""
    lines: list[str] = []
    for idx, (cypher, params) in enumerate(batches):
        if idx >= limit:
            lines.append(f"... 총 {idx + 1}개 이상의 statement가 생성되었습니다.")
            break
        lines.append(cypher)
        lines.append(f"PARAMS {params}")
    return "\n".join(lines)
