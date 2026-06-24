"""샘플 온톨로지 빌드의 회귀 테스트.

이 테스트는 내부 구현 세부사항보다 파이프라인 경계에서 동작을 검증한다.
향후 매핑 규칙이나 ontology 구조가 바뀌더라도 프로젝트의 핵심 약속이 깨지면
빠르게 실패하도록 구성했다.

- 원천 record는 canonical ontology entity/relationship로 변환되어야 한다.
- canonical graph는 RDF로 export되어야 한다.
- canonical graph는 Neo4j Cypher batch로 변환되어야 한다.
"""

from ontology_agent.graph.neo4j_loader import build_cypher_batches
from ontology_agent.graph.rdf_builder import canonical_to_rdf
from ontology_agent.agent.nl_query import (
    build_query,
    build_query_from_id,
    load_direct_cypher_harness,
    normalize_and_validate_direct_cypher,
    summarize_answer,
)
from ontology_agent.pipeline import build_sample_graph
from techdoc_wiki.export import export_jsonl
from techdoc_wiki.pipeline import build_wiki_docs
from techdoc_wiki.search import search_documents, term_rows


def test_sample_mapping_builds_expected_graph():
    """P&ID, EAM, RTDB, 문서 샘플이 하나의 그래프로 병합되는지 확인한다."""
    graph = build_sample_graph()

    # 샘플 데이터는 단순 행 목록이 아니라 자산/태그/시스템/측정점/문서/
    # failure mode/maintenance activity와 그 관계까지 생성해야 한다.
    assert len(graph.entities) >= 45
    assert any(entity.entity_id == "asset:A-000101" for entity in graph.entities)
    assert any(entity.entity_id == "failure_event:FE-2026-0001" for entity in graph.entities)
    assert any(entity.entity_id == "maintenance_action:ACT-2026-0001" for entity in graph.entities)
    assert any(rel.relationship_type == "HAS_FAILURE_MODE" for rel in graph.relationships)
    assert any(rel.relationship_type == "MITIGATED_BY" for rel in graph.relationships)


def test_sample_graph_exports_to_rdf():
    """Canonical graph가 ontology metadata를 포함한 RDF triple로 변환되는지 확인한다."""
    canonical = build_sample_graph()
    rdf_graph = canonical_to_rdf(canonical)

    # RDF 결과에는 instance triple뿐 아니라 reference ontology triple도 포함된다.
    # 따라서 단순 entity 개수보다 triple 수가 많아야 정상이다.
    assert len(rdf_graph) > len(canonical.entities)


def test_sample_graph_generates_cypher():
    """Neo4j export가 parameterized MERGE statement를 생성하는지 확인한다."""
    canonical = build_sample_graph()
    batches = build_cypher_batches(canonical)

    # loader는 반복 적재 시 노드 중복을 피하기 위해 MERGE를 사용한다.
    assert batches
    assert "MERGE" in batches[0][0]


def test_natural_language_query_routes_to_failure_history():
    """한국어 자연어 질의가 장애이력 Cypher로 라우팅되는지 확인한다."""
    query = build_query("P-101A 장애이력 알려줘")

    assert query.title == "장애/고장 이력"
    assert query.params["identifier"] == "P-101A"
    assert "ReliabilityEvent" in query.cypher
    assert "t.name = $identifier" in query.cypher


def test_natural_language_answer_summary():
    """조회 row를 현업 사용자가 읽을 수 있는 한국어 답변으로 요약한다."""
    query = build_query("반복 장애가 많은 설비는?")
    answer = summarize_answer(query, [{"asset_name": "Charge Pump A", "failure_count": 2, "downtime_hours": 8.5}])

    assert "반복 장애가 많은 설비" in answer
    assert "Charge Pump A" in answer


def test_llm_harness_only_builds_whitelisted_queries():
    """LLM이 선택한 결과라도 whitelist query_id와 검증된 identifier만 Cypher가 된다."""
    query = build_query_from_id("failure_history", "P-101A; MATCH (n) DETACH DELETE n")

    assert query.params["identifier"] == "P-101A"
    assert "DELETE" not in query.cypher


def test_llm_harness_rejects_unknown_query_id():
    """허용되지 않은 query_id는 실행 가능한 Cypher로 변환하지 않는다."""
    try:
        build_query_from_id("write_anything", "P-101A")
    except ValueError as exc:
        assert "허용되지 않은 query_id" in str(exc)
    else:
        raise AssertionError("unknown query_id should fail")


def test_direct_cypher_harness_accepts_read_only_query():
    """LLM 직접 Cypher도 harness를 통과한 read-only query만 실행 가능하다."""
    harness = load_direct_cypher_harness()
    cypher = normalize_and_validate_direct_cypher(
        "MATCH (a:Asset)-[:HAS_TAG]->(t:Tag) RETURN a.name AS asset, t.name AS tag",
        harness,
    )

    assert "LIMIT" in cypher
    assert "Asset" in cypher


def test_direct_cypher_harness_rejects_write_query():
    """쓰기/삭제 Cypher는 LLM이 생성해도 실행 전에 차단한다."""
    harness = load_direct_cypher_harness()
    try:
        normalize_and_validate_direct_cypher("MATCH (a:Asset) DELETE a", harness)
    except RuntimeError as exc:
        assert "금지된 Cypher" in str(exc)
    else:
        raise AssertionError("write query should fail")


def test_direct_cypher_harness_rejects_unknown_label():
    """허용되지 않은 label/relationship type은 실행하지 않는다."""
    harness = load_direct_cypher_harness()
    try:
        normalize_and_validate_direct_cypher("MATCH (x:SecretNode) RETURN x LIMIT 10", harness)
    except RuntimeError as exc:
        assert "허용되지 않은" in str(exc)
    else:
        raise AssertionError("unknown label should fail")


def test_techdoc_wiki_builds_normalized_documents():
    """기술문서 샘플을 표준용어가 매핑된 normalized document로 변환한다."""
    docs = build_wiki_docs()

    assert len(docs) >= 6
    assert any("Mechanical Seal" in doc.normalized_text for doc in docs)
    assert any(row["canonical_term"] == "External Leakage" for row in term_rows(docs))


def test_techdoc_wiki_search_and_export(tmp_path):
    """문서 검색과 JSONL export가 향후 연계 가능한 형태로 동작하는지 확인한다."""
    docs = build_wiki_docs()
    results = search_documents(docs, "P-101A")
    output = export_jsonl(docs, tmp_path / "normalized_docs.jsonl")

    assert results
    assert output.exists()
    assert "future_integration" in output.read_text(encoding="utf-8")
