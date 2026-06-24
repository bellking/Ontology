from __future__ import annotations

from ontology_agent.extraction.models import CanonicalEntity, CanonicalGraph, CanonicalRelationship, SourceRecord
from ontology_agent.mapping.rules import MappingRules, render_template


class MappingEngine:
    """SourceRecord 목록을 CanonicalGraph로 변환하는 매핑 엔진."""

    def __init__(self, rules: MappingRules):
        # rules는 configs/mapping_rules.json에서 로드된 고객사별 매핑 정의다.
        self.rules = rules

    def map_records(self, records: list[SourceRecord]) -> CanonicalGraph:
        """원천 레코드를 순회하며 노드와 관계를 생성하고 중복을 병합한다."""
        entities: dict[str, CanonicalEntity] = {}
        relationships: dict[tuple[str, str, str], CanonicalRelationship] = {}

        for record in records:
            source_rules = self.rules.sources.get(record.source_kind)
            if not source_rules:
                # 정의되지 않은 source_kind는 파이프라인을 중단하지 않고 건너뛴다.
                continue

            # 템플릿 렌더링에서 external_id/source_id도 사용할 수 있도록 payload에 합친다.
            payload = {"external_id": record.external_id, "source_id": record.source_id, **record.payload}
            for rule in source_rules.entities:
                entity_id = render_template(rule.id_template, payload)
                # 같은 entity_id가 여러 원천에서 나오면 하나의 엔티티로 병합한다.
                entity = entities.setdefault(
                    entity_id,
                    CanonicalEntity(entity_id=entity_id, labels=list(rule.labels), properties={}),
                )
                # 같은 노드가 Asset과 Tag 같은 복수 label을 가질 수 있으므로 누적한다.
                entity.labels = sorted(set(entity.labels).union(rule.labels))
                entity.properties.update(_map_properties(rule.property_map, payload))
                # provenance 추적을 위해 이 노드를 만든 원천 레코드를 보존한다.
                entity.source_records.append(record)

            for rule in source_rules.relationships:
                if rule.when_field_present and not payload.get(rule.when_field_present):
                    # 연결 대상 필드가 비어 있으면 불완전한 관계를 만들지 않는다.
                    continue
                relationship = CanonicalRelationship(
                    start_id=render_template(rule.start_template, payload),
                    relationship_type=rule.type,
                    end_id=render_template(rule.end_template, payload),
                    properties=_map_properties(rule.property_map, payload),
                )
                # 동일한 start/type/end 관계는 마지막 값으로 병합하여 중복 edge를 막는다.
                relationships[(relationship.start_id, relationship.relationship_type, relationship.end_id)] = relationship

        return CanonicalGraph(entities=list(entities.values()), relationships=list(relationships.values()))


def _map_properties(property_map: dict[str, str], payload: dict[str, object]) -> dict[str, object]:
    """매핑 규칙에 따라 source field를 ontology property로 복사한다."""
    mapped: dict[str, object] = {}
    for target, source in property_map.items():
        value = payload.get(source)
        if value not in (None, ""):
            mapped[target] = value
    return mapped
