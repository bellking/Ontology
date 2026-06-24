from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable

from ontology_agent.extraction.models import SourceKind, SourceRecord


def load_csv_records(path: Path, source_kind: SourceKind, source_id: str | None = None) -> list[SourceRecord]:
    """CSV 원천 파일을 SourceRecord 목록으로 변환한다.

    설비/정비 데이터 파일은 현업 엔지니어가 직접 열어보는 경우가 많다.
    그래서 "#"로 시작하는 줄은 설명용 주석으로 보고 DictReader에 넘기지 않는다.
    이 덕분에 CSV 파일 안에 필드 설명을 넣어도 매핑 파이프라인이 깨지지 않는다.
    """
    with path.open(newline="", encoding="utf-8") as handle:
        # 주석 줄을 제거한 뒤 첫 번째 실제 CSV 행을 header로 사용한다.
        rows = (line for line in handle if not line.lstrip().startswith("#"))
        reader = csv.DictReader(rows)
        return [
            SourceRecord(
                source_kind=source_kind,
                # source_id를 명시하지 않으면 파일 stem을 원천 식별자로 사용한다.
                source_id=source_id or path.stem,
                # tag/asset_id/point_id/event_id/action_id처럼 원천별 대표 키를 external_id로 선택한다.
                external_id=_first_present(
                    row,
                    ("event_id", "action_id", "tag", "asset_id", "point_id", "document_id", "id"),
                )
                or f"{path.stem}-{idx}",
                # 빈 값은 payload에서 제거하여 매핑 시 불필요한 속성이 생기지 않게 한다.
                payload={key: value for key, value in row.items() if value not in (None, "")},
            )
            for idx, row in enumerate(reader, start=1)
        ]


def load_document_facts(path: Path, source_id: str | None = None) -> list[SourceRecord]:
    """문서 추출 결과 JSON을 document SourceRecord 목록으로 변환한다."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("문서 추출 JSON은 fact 객체의 리스트여야 합니다.")
    return [
        SourceRecord(
            source_kind="document",
            # 문서 fact는 fact_id가 가장 명확한 provenance 키이고,
            # 없으면 document_id 또는 순번 기반 id를 사용한다.
            source_id=source_id or path.stem,
            external_id=str(item.get("fact_id") or item.get("document_id") or f"{path.stem}-{idx}"),
            payload=item,
        )
        for idx, item in enumerate(data, start=1)
    ]


def load_all_sources(paths: Iterable[tuple[Path, SourceKind]]) -> list[SourceRecord]:
    """여러 원천 파일을 한 번에 읽어 SourceRecord 목록으로 합친다."""
    records: list[SourceRecord] = []
    for path, source_kind in paths:
        # 문서 fact는 JSON list이고, 나머지 샘플 원천은 CSV이므로 분기한다.
        if source_kind == "document":
            records.extend(load_document_facts(path))
        else:
            records.extend(load_csv_records(path, source_kind))
    return records


def _first_present(row: dict[str, str], keys: tuple[str, ...]) -> str | None:
    """후보 키 중 첫 번째로 값이 존재하는 필드를 반환한다."""
    for key in keys:
        value = row.get(key)
        if value:
            return value
    return None
