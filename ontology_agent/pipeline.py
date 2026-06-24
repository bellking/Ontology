from __future__ import annotations

from pathlib import Path

from ontology_agent.config import Neo4jSettings
from ontology_agent.extraction.parsers import load_all_sources
from ontology_agent.graph.neo4j_loader import build_cypher_batches, format_cypher_preview, load_to_neo4j
from ontology_agent.graph.rdf_builder import canonical_to_rdf
from ontology_agent.mapping.mapper import MappingEngine
from ontology_agent.mapping.rules import MappingRules


# 샘플 파이프라인에서 읽을 원천 파일 목록.
# 실제 프로젝트에서는 이 부분을 고객사 connector 또는 배치 입력 목록으로 교체한다.
SAMPLE_SOURCES = (
    (Path("data/samples/pid_tags.csv"), "pid"),
    (Path("data/samples/eam_assets.csv"), "eam"),
    (Path("data/samples/rtdb_points.csv"), "rtdb"),
    (Path("data/samples/failure_history.csv"), "failure_history"),
    (Path("data/samples/action_history.csv"), "action_history"),
    (Path("data/samples/document_facts.json"), "document"),
)


def build_sample_graph(mapping_path: Path = Path("configs/mapping_rules.json")):
    """샘플 원천 데이터를 읽고 mapping_rules.json을 적용해 canonical graph를 만든다."""
    # 1단계: P&ID/EAM/RTDB/문서 fact를 공통 SourceRecord 형식으로 적재한다.
    records = load_all_sources(SAMPLE_SOURCES)
    # 2단계: 고객사별 필드명을 canonical ontology 필드로 바꾸는 규칙을 읽는다.
    rules = MappingRules.from_file(mapping_path)
    # 3단계: 엔티티/관계를 생성하고 중복 id를 기준으로 병합한다.
    return MappingEngine(rules).map_records(records)


def export_sample_rdf(output_path: Path = Path("ontology_graph.ttl")) -> Path:
    """샘플 canonical graph를 RDF/Turtle 파일로 저장한다."""
    canonical = build_sample_graph()
    rdf_graph = canonical_to_rdf(canonical)
    # Turtle은 사람이 읽기 쉽고 ontology 리뷰 도구에서도 다루기 편하다.
    rdf_graph.serialize(destination=str(output_path), format="turtle")
    return output_path


def preview_sample_cypher(limit: int = 20) -> str:
    """Neo4j 적재 전에 생성될 Cypher 일부를 문자열로 미리 본다."""
    canonical = build_sample_graph()
    return format_cypher_preview(build_cypher_batches(canonical), limit=limit)


def load_sample_to_neo4j(settings: Neo4jSettings | None = None) -> None:
    """샘플 canonical graph를 현재 환경 변수에 지정된 Neo4j로 적재한다."""
    load_to_neo4j(build_sample_graph(), settings=settings)
