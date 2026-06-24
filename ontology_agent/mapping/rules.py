from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class EntityRule(BaseModel):
    """원천 레코드 하나에서 canonical entity를 만드는 규칙."""

    # Python format 문자열이다. 예: "asset:{asset_id}".
    id_template: str
    # 생성할 그래프 label 목록. Neo4j label 및 RDF class로 사용된다.
    labels: list[str]
    # {ontology_property: source_payload_field} 구조의 속성 매핑.
    property_map: dict[str, str] = Field(default_factory=dict)


class RelationshipRule(BaseModel):
    """원천 레코드 하나에서 canonical relationship을 만드는 규칙."""

    # 시작/끝 템플릿은 같은 payload를 기준으로 렌더링된다.
    start_template: str
    type: str
    end_template: str
    # 관계 속성이 필요할 때 사용하는 선택 매핑이다.
    property_map: dict[str, str] = Field(default_factory=dict)
    # 특정 필드가 있을 때만 관계를 만들고 싶을 때 사용한다.
    when_field_present: str | None = None


class SourceMapping(BaseModel):
    """특정 source_kind에 적용할 entity/relationship 규칙 묶음."""

    entities: list[EntityRule] = Field(default_factory=list)
    relationships: list[RelationshipRule] = Field(default_factory=list)


class MappingRules(BaseModel):
    """전체 원천 시스템별 매핑 규칙."""

    sources: dict[str, SourceMapping]

    @classmethod
    def from_file(cls, path: Path) -> "MappingRules":
        """JSON 매핑 파일을 읽어 Pydantic 모델로 검증한다."""
        return cls.model_validate(json.loads(path.read_text(encoding="utf-8")))


def render_template(template: str, payload: dict[str, Any]) -> str:
    """payload 값을 이용해 id_template/start_template/end_template을 렌더링한다."""
    try:
        return template.format(**payload)
    except KeyError as exc:
        missing = exc.args[0]
        raise ValueError(f"템플릿 '{template}'에 필요한 필드 '{missing}'가 없습니다.") from exc
