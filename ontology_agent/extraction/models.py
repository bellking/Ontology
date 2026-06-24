from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


# 현재 파이프라인이 지원하는 원천 시스템 종류.
# pid: P&ID/도면 태그, eam: 자산/작업오더, rtdb: historian point,
# failure_history: 장애/고장 이벤트, action_history: 조치/정비 실행 이력,
# document: Datasheet/Manual/Report에서 추출한 fact.
SourceKind = Literal["pid", "eam", "rtdb", "failure_history", "action_history", "document"]


class SourceRecord(BaseModel):
    """원천 데이터 한 행 또는 한 fact를 표준화한 입력 레코드."""

    # 어떤 종류의 원천에서 온 데이터인지 표시한다.
    source_kind: SourceKind
    # 파일명, 시스템명, 추출 배치명 등 원천을 식별하는 값이다.
    source_id: str
    # 원천 시스템 내부의 고유 id/tag/work order/fact id이다.
    external_id: str
    # 원천 필드 전체를 보존한다. 매핑 규칙은 이 payload의 키를 참조한다.
    payload: dict[str, Any] = Field(default_factory=dict)


class CanonicalEntity(BaseModel):
    """Neo4j node 또는 RDF subject로 변환될 표준 엔티티."""

    # 그래프 전체에서 중복 제거 기준이 되는 내부 엔티티 id.
    entity_id: str
    # Neo4j label 및 RDF class로 사용할 논리 타입 목록.
    labels: list[str]
    # 엔티티에 부여할 속성. 원천 필드명은 mapping_rules.json에서 변환된다.
    properties: dict[str, Any] = Field(default_factory=dict)
    # 이 엔티티를 만들거나 보강한 원천 레코드 목록. provenance 추적용이다.
    source_records: list[SourceRecord] = Field(default_factory=list)


class CanonicalRelationship(BaseModel):
    """Neo4j relationship 또는 RDF predicate triple로 변환될 표준 관계."""

    # 시작 엔티티 id.
    start_id: str
    # 관계 타입. Neo4j에서는 relationship type, RDF에서는 property로 매핑된다.
    relationship_type: str
    # 종료 엔티티 id.
    end_id: str
    # 관계 자체의 속성. 예: 신뢰도, 추출 방식, 유효 기간 등.
    properties: dict[str, Any] = Field(default_factory=dict)


class CanonicalGraph(BaseModel):
    """매핑 계층의 최종 산출물인 canonical graph."""

    # 중복 제거가 끝난 노드 목록.
    entities: list[CanonicalEntity] = Field(default_factory=list)
    # 중복 제거가 끝난 관계 목록.
    relationships: list[CanonicalRelationship] = Field(default_factory=list)
