from __future__ import annotations

import re
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from neo4j import GraphDatabase

from ontology_agent.config import Neo4jSettings


@dataclass(frozen=True)
class QuerySpec:
    """자연어 질의를 실행 가능한 Cypher와 화면 설명으로 변환한 결과."""

    title: str
    cypher: str
    params: dict[str, Any]


@dataclass(frozen=True)
class LlmPlan:
    """LLM이 선택한 질의 계획.

    Harness 원칙:
    - LLM은 Cypher를 생성하지 않는다.
    - LLM은 아래 ALLOWED_QUERY_IDS 중 하나만 선택한다.
    - identifier는 코드에서 다시 검증한다.
    """

    query_id: str
    identifier: str
    rationale: str


@dataclass(frozen=True)
class DirectCypherHarness:
    """LLM 직접 Cypher 생성 모드의 실행 전 검증 설정."""

    max_rows: int
    require_limit: bool
    allowed_start_keywords: tuple[str, ...]
    forbidden_keywords: tuple[str, ...]
    allowed_labels: tuple[str, ...]
    allowed_relationship_types: tuple[str, ...]
    schema_description: str


ASSET_OR_TAG_PATTERN = re.compile(r"\b([A-Z]-\d{6}|[A-Z]{1,3}-\d{3}[A-Z]?|[A-Z]{1,2}\d{3})\b")
DEFAULT_DIRECT_CYPHER_HARNESS_PATH = Path("configs/llm_cypher_harness.json")
ALLOWED_QUERY_IDS = {
    "bad_actor",
    "critical_assets",
    "rtdb_signals",
    "action_history",
    "failure_history",
    "asset_summary",
}


def build_query(question: str) -> QuerySpec:
    """한국어 자연어 질의를 사전 정의된 reliability query로 라우팅한다.

    초기 버전은 운영 안정성을 위해 LLM이 임의 Cypher를 만들지 않는다.
    대신 현업에서 자주 묻는 질의를 keyword와 asset/tag id로 분류한다.
    """
    normalized = question.strip()
    lowered = normalized.lower()
    identifier = _extract_identifier(normalized)

    if any(keyword in lowered for keyword in ("bad actor", "반복", "많이", "상위", "빈번")):
        return build_query_from_id("bad_actor", identifier)

    if any(keyword in lowered for keyword in ("중요", "critical", "criticality", "위험")):
        return build_query_from_id("critical_assets", identifier)

    if any(keyword in lowered for keyword in ("rtdb", "측정", "센서", "신호", "trend", "트렌드")):
        return build_query_from_id("rtdb_signals", identifier)

    if any(keyword in lowered for keyword in ("조치", "정비", "work order", "작업", "복구", "action")):
        return build_query_from_id("action_history", identifier)

    if any(keyword in lowered for keyword in ("장애", "고장", "failure", "trip", "이력", "원인")):
        return build_query_from_id("failure_history", identifier)

    return build_query_from_id("asset_summary", identifier)


def build_query_from_id(query_id: str, identifier: str | None = None) -> QuerySpec:
    """검증된 query_id와 identifier로 whitelist Cypher를 생성한다."""
    identifier = _sanitize_identifier(identifier)

    if query_id == "bad_actor":
        return QuerySpec(
            title="반복 장애가 많은 설비",
            cypher="""
MATCH (e:ReliabilityEvent)-[:HAS_ASSET]->(a:Asset)
OPTIONAL MATCH (e)-[:HAS_FAILURE_MODE]->(fm:FailureMode)
RETURN a.entity_id AS asset_id,
       coalesce(a.name, a.asset_id, a.entity_id) AS asset_name,
       count(DISTINCT e) AS failure_count,
       collect(DISTINCT fm.name) AS failure_modes,
       sum(toFloat(coalesce(e.downtime_hours, '0'))) AS downtime_hours
ORDER BY failure_count DESC, downtime_hours DESC
LIMIT 10
""",
            params={},
        )

    if query_id == "critical_assets":
        return QuerySpec(
            title="중요도 높은 설비와 관련 failure mode",
            cypher="""
MATCH (a:Asset)
WHERE a.criticality IS NOT NULL
OPTIONAL MATCH (a)-[:HAS_FAILURE_MODE]->(fm:FailureMode)
OPTIONAL MATCH (a)<-[:HAS_ASSET]-(e:ReliabilityEvent)
RETURN a.entity_id AS asset_id,
       coalesce(a.name, a.asset_id, a.entity_id) AS asset_name,
       a.criticality AS criticality,
       collect(DISTINCT fm.name) AS failure_modes,
       count(DISTINCT e) AS failure_count
ORDER BY toInteger(a.criticality) DESC, failure_count DESC
LIMIT 15
""",
            params={},
        )

    if query_id == "rtdb_signals":
        return QuerySpec(
            title="설비/태그 관련 RTDB 측정 신호",
            cypher="""
MATCH (a:Asset)-[:HAS_TAG]->(t:Tag)
MATCH (t)-[:MEASURED_BY]->(mp:MeasurementPoint)
WHERE ($identifier = '' OR a.entity_id CONTAINS $identifier OR a.asset_id = $identifier OR t.name = $identifier)
RETURN coalesce(a.name, a.asset_id, a.entity_id) AS asset_name,
       t.name AS tag,
       mp.point_id AS point_id,
       mp.name AS point_name,
       mp.unit AS unit,
       mp.signal_type AS signal_type
ORDER BY asset_name, point_id
LIMIT 30
""",
            params={"identifier": identifier or ""},
        )

    if query_id == "action_history":
        return QuerySpec(
            title="장애 관련 조치/정비 이력",
            cypher="""
MATCH (act:MaintenanceActivity)-[:HAS_ASSET]->(a:Asset)
OPTIONAL MATCH (act)-[:HAS_TAG]->(t:Tag)
WITH act, a, t
WHERE ($identifier = '' OR a.entity_id CONTAINS $identifier OR a.asset_id = $identifier OR t.name = $identifier)
OPTIONAL MATCH (e:ReliabilityEvent)-[:MITIGATED_BY]->(act)
OPTIONAL MATCH (wo:WorkOrder)-[:HAS_ACTION]->(act)
RETURN coalesce(a.name, a.asset_id, a.entity_id) AS asset_name,
       t.name AS tag,
       act.action_date AS action_date,
       act.action_type AS action_type,
       act.name AS action_summary,
       act.result AS result,
       act.follow_up_required AS follow_up_required,
       wo.work_order_id AS work_order_id,
       e.event_id AS event_id
ORDER BY action_date DESC
LIMIT 30
""",
            params={"identifier": identifier or ""},
        )

    if query_id == "failure_history":
        return QuerySpec(
            title="장애/고장 이력",
            cypher="""
MATCH (e:ReliabilityEvent)-[:HAS_ASSET]->(a:Asset)
OPTIONAL MATCH (e)-[:HAS_TAG]->(t:Tag)
WITH e, a, t
WHERE ($identifier = '' OR a.entity_id CONTAINS $identifier OR a.asset_id = $identifier OR t.name = $identifier)
OPTIONAL MATCH (e)-[:HAS_FAILURE_MODE]->(fm:FailureMode)
RETURN coalesce(a.name, a.asset_id, a.entity_id) AS asset_name,
       t.name AS tag,
       e.event_id AS event_id,
       e.event_date AS event_date,
       fm.name AS failure_mode,
       e.symptom AS symptom,
       e.severity AS severity,
       e.downtime_hours AS downtime_hours,
       e.root_cause AS root_cause
ORDER BY event_date DESC
LIMIT 30
""",
            params={"identifier": identifier or ""},
        )

    if query_id != "asset_summary":
        raise ValueError(f"허용되지 않은 query_id입니다: {query_id}")

    return QuerySpec(
        title="설비 요약",
        cypher="""
MATCH (a:Asset)
OPTIONAL MATCH (a)-[:HAS_TAG]->(t:Tag)
WITH a, t
WHERE ($identifier = '' OR a.entity_id CONTAINS $identifier OR a.asset_id = $identifier OR t.name = $identifier)
OPTIONAL MATCH (a)-[:HAS_EQUIPMENT_CLASS]->(ec:EquipmentClass)
OPTIONAL MATCH (a)-[:HAS_FAILURE_MODE]->(fm:FailureMode)
RETURN a.entity_id AS asset_id,
       coalesce(a.name, a.asset_id, a.entity_id) AS asset_name,
       collect(DISTINCT t.name) AS tags,
       collect(DISTINCT ec.name) AS equipment_classes,
       a.criticality AS criticality,
       a.maintenance_strategy AS maintenance_strategy,
       collect(DISTINCT fm.name) AS failure_modes
ORDER BY asset_name
LIMIT 20
""",
        params={"identifier": identifier or ""},
    )


def ask_neo4j(
    question: str,
    settings: Neo4jSettings | None = None,
    *,
    use_llm: bool = False,
    use_llm_direct_cypher: bool = False,
    openai_api_key: str | None = None,
    model: str = "gpt-4.1-mini",
    harness_path: Path = DEFAULT_DIRECT_CYPHER_HARNESS_PATH,
) -> tuple[QuerySpec, list[dict[str, Any]], str]:
    """자연어 질의를 Neo4j에 실행하고 요약 답변을 반환한다."""
    settings = settings or Neo4jSettings.from_env()
    if use_llm_direct_cypher:
        query = build_direct_cypher_with_llm(question, api_key=openai_api_key, model=model, harness_path=harness_path)
    elif use_llm:
        query = build_query_with_llm(question, api_key=openai_api_key, model=model)
    else:
        query = build_query(question)
    driver = GraphDatabase.driver(settings.uri, auth=(settings.user, settings.password))
    try:
        with driver.session(database=settings.database) as session:
            rows = [dict(record) for record in session.run(query.cypher, **query.params)]
    finally:
        driver.close()
    if use_llm or use_llm_direct_cypher:
        return query, rows, summarize_answer_with_llm(question, query, rows, api_key=openai_api_key, model=model)
    return query, rows, summarize_answer(query, rows)


def build_query_with_llm(question: str, *, api_key: str | None = None, model: str = "gpt-4.1-mini") -> QuerySpec:
    """OpenAI LLM을 사용해 일반 질문을 허용된 query template으로 라우팅한다.

    LLM은 query_id와 identifier만 반환한다. Cypher는 반드시 build_query_from_id에서
    생성하므로 임의 write query, schema 외 조회, prompt injection을 차단한다.
    """
    plan = plan_with_llm(question, api_key=api_key, model=model)
    return build_query_from_id(plan.query_id, plan.identifier)


def plan_with_llm(question: str, *, api_key: str | None = None, model: str = "gpt-4.1-mini") -> LlmPlan:
    """LLM으로 질문 의도를 분류하되 JSON whitelist 결과만 허용한다."""
    if not (api_key or os.getenv("OPENAI_API_KEY")):
        raise RuntimeError("ChatGPT LLM Harness를 사용하려면 OPENAI_API_KEY 또는 UI의 API Key 입력값이 필요합니다.")

    from openai import OpenAI

    client = OpenAI(api_key=api_key or os.getenv("OPENAI_API_KEY"))
    response = client.responses.create(
        model=model,
        temperature=0,
        max_output_tokens=300,
        input=[
            {
                "role": "system",
                "content": (
                    "너는 정유/석유화학 Reliability/Maintenance ontology graph 질의 라우터다. "
                    "절대 Cypher를 생성하지 말고, 허용된 query_id 중 하나만 선택한다. "
                    "모르는 내용은 가장 가까운 안전한 query_id(asset_summary)를 선택한다. "
                    "출력은 JSON object 하나만 허용된다."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "question": question,
                        "allowed_query_ids": sorted(ALLOWED_QUERY_IDS),
                        "query_id_meaning": {
                            "bad_actor": "반복 장애, 장애 빈도 상위 설비, bad actor",
                            "critical_assets": "중요도/criticality/위험도 높은 설비",
                            "rtdb_signals": "RTDB, historian, 센서, 측정 신호",
                            "action_history": "조치 이력, 정비 이력, work order, 복구 작업",
                            "failure_history": "장애 이력, 고장 이력, trip, root cause",
                            "asset_summary": "일반 설비 요약, class, tag, failure mode",
                        },
                        "identifier_rule": "질문에 asset id(A-000101), tag(P-101A, E-201, K-401 등)가 있으면 그대로 추출하고 없으면 빈 문자열.",
                        "required_json_schema": {
                            "query_id": "allowed_query_ids 중 하나",
                            "identifier": "검증 가능한 asset id 또는 tag. 없으면 빈 문자열",
                            "rationale": "20자 이내 한국어 이유",
                        },
                    },
                    ensure_ascii=False,
                ),
            },
        ],
    )
    text = response.output_text.strip()
    data = _load_json_object(text)
    query_id = str(data.get("query_id", "asset_summary"))
    if query_id not in ALLOWED_QUERY_IDS:
        query_id = "asset_summary"
    return LlmPlan(
        query_id=query_id,
        identifier=_sanitize_identifier(str(data.get("identifier") or "")),
        rationale=str(data.get("rationale") or ""),
    )


def load_direct_cypher_harness(path: Path = DEFAULT_DIRECT_CYPHER_HARNESS_PATH) -> DirectCypherHarness:
    """직접 Cypher 생성 모드의 harness 설정 파일을 읽는다."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return DirectCypherHarness(
        max_rows=int(data.get("max_rows", 50)),
        require_limit=bool(data.get("require_limit", True)),
        allowed_start_keywords=tuple(data.get("allowed_start_keywords", ["MATCH", "OPTIONAL MATCH", "WITH"])),
        forbidden_keywords=tuple(data.get("forbidden_keywords", [])),
        allowed_labels=tuple(data.get("allowed_labels", [])),
        allowed_relationship_types=tuple(data.get("allowed_relationship_types", [])),
        schema_description=str(data.get("schema_description", "")),
    )


def build_direct_cypher_with_llm(
    question: str,
    *,
    api_key: str | None = None,
    model: str = "gpt-4.1-mini",
    harness_path: Path = DEFAULT_DIRECT_CYPHER_HARNESS_PATH,
) -> QuerySpec:
    """LLM이 직접 생성한 Cypher를 harness 검증 후 QuerySpec으로 반환한다."""
    if not (api_key or os.getenv("OPENAI_API_KEY")):
        raise RuntimeError("LLM 직접 Cypher 생성 모드를 사용하려면 OPENAI_API_KEY 또는 UI의 API Key 입력값이 필요합니다.")

    from openai import OpenAI

    harness = load_direct_cypher_harness(harness_path)
    client = OpenAI(api_key=api_key or os.getenv("OPENAI_API_KEY"))
    response = client.responses.create(
        model=model,
        temperature=0,
        max_output_tokens=900,
        input=[
            {
                "role": "system",
                "content": (
                    "너는 Neo4j Cypher를 생성하는 보조자다. "
                    "반드시 읽기 전용 단일 Cypher statement만 생성한다. "
                    "CREATE, MERGE, DELETE, SET, REMOVE, DROP, LOAD CSV, CALL, APOC, DBMS를 절대 사용하지 않는다. "
                    "제공된 schema와 허용 label/relationship만 사용한다. "
                    "반드시 LIMIT을 포함한다. 출력은 JSON object 하나만 허용된다."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "question": question,
                        "schema": harness.schema_description,
                        "allowed_labels": list(harness.allowed_labels),
                        "allowed_relationship_types": list(harness.allowed_relationship_types),
                        "max_rows": harness.max_rows,
                        "required_json_schema": {
                            "title": "짧은 한국어 제목",
                            "cypher": "읽기 전용 단일 Cypher. parameter 없이 literal 또는 pattern matching 사용.",
                            "rationale": "20자 이내 한국어 이유",
                        },
                    },
                    ensure_ascii=False,
                ),
            },
        ],
    )
    data = _load_json_object(response.output_text.strip())
    title = str(data.get("title") or "LLM 직접 Cypher 질의")
    cypher = normalize_and_validate_direct_cypher(str(data.get("cypher") or ""), harness)
    return QuerySpec(title=title, cypher=cypher, params={})


def normalize_and_validate_direct_cypher(cypher: str, harness: DirectCypherHarness) -> str:
    """LLM 생성 Cypher를 실행 전에 read-only harness로 검증한다."""
    cleaned = _strip_code_fence(cypher).strip()
    if not cleaned:
        raise RuntimeError("LLM이 빈 Cypher를 생성했습니다.")
    if ";" in cleaned:
        raise RuntimeError("LLM 직접 Cypher는 세미콜론 또는 다중 statement를 사용할 수 없습니다.")

    upper = re.sub(r"\s+", " ", cleaned.upper()).strip()
    if not any(upper.startswith(keyword) for keyword in harness.allowed_start_keywords):
        raise RuntimeError(f"Cypher는 {', '.join(harness.allowed_start_keywords)} 중 하나로 시작해야 합니다.")

    for keyword in harness.forbidden_keywords:
        if re.search(rf"\b{re.escape(keyword.upper())}\b", upper):
            raise RuntimeError(f"금지된 Cypher 키워드가 포함되었습니다: {keyword}")

    allowed_symbols = set(harness.allowed_labels).union(harness.allowed_relationship_types)
    for symbol in re.findall(r":`?([A-Za-z_][A-Za-z0-9_]*)`?", cleaned):
        if symbol not in allowed_symbols:
            raise RuntimeError(f"허용되지 않은 label/relationship type입니다: {symbol}")

    if harness.require_limit:
        cleaned = _ensure_limit(cleaned, harness.max_rows)
    return cleaned


def _ensure_limit(cypher: str, max_rows: int) -> str:
    """LIMIT이 없으면 추가하고, 너무 큰 LIMIT은 harness max_rows로 낮춘다."""
    match = re.search(r"\bLIMIT\s+(\d+)\b", cypher, flags=re.IGNORECASE)
    if not match:
        return f"{cypher}\nLIMIT {max_rows}"
    requested = int(match.group(1))
    if requested <= max_rows:
        return cypher
    return cypher[: match.start(1)] + str(max_rows) + cypher[match.end(1) :]


def _strip_code_fence(text: str) -> str:
    """LLM이 실수로 붙인 markdown code fence를 제거한다."""
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:cypher)?\s*", "", stripped, flags=re.IGNORECASE)
        stripped = re.sub(r"\s*```$", "", stripped)
    return stripped


def summarize_answer(query: QuerySpec, rows: list[dict[str, Any]]) -> str:
    """조회 결과를 짧은 한국어 답변으로 요약한다."""
    if not rows:
        return f"{query.title}에 해당하는 결과가 없습니다. 설비 ID, tag, 또는 질의 키워드를 바꿔보세요."

    lines = [f"{query.title} 결과 {len(rows)}건입니다."]
    for row in rows[:5]:
        lines.append(" - " + _format_row(row))
    if len(rows) > 5:
        lines.append(f" - 그 외 {len(rows) - 5}건은 표에서 확인하세요.")
    return "\n".join(lines)


def summarize_answer_with_llm(
    question: str,
    query: QuerySpec,
    rows: list[dict[str, Any]],
    *,
    api_key: str | None = None,
    model: str = "gpt-4.1-mini",
) -> str:
    """조회 결과 row만 근거로 LLM 답변을 생성한다."""
    if not rows:
        return summarize_answer(query, rows)
    if not (api_key or os.getenv("OPENAI_API_KEY")):
        return summarize_answer(query, rows)

    from openai import OpenAI

    # 결과 row는 최대 30건, 각 값은 문자열 500자 이하로 제한해 prompt 주입과 비용을 줄인다.
    bounded_rows = [_bound_row(row) for row in rows[:30]]
    client = OpenAI(api_key=api_key or os.getenv("OPENAI_API_KEY"))
    response = client.responses.create(
        model=model,
        temperature=0,
        max_output_tokens=700,
        input=[
            {
                "role": "system",
                "content": (
                    "너는 조회 결과만 근거로 답하는 Reliability/Maintenance 분석 보조자다. "
                    "제공된 rows에 없는 사실, 원인, 수치, 권고를 만들지 않는다. "
                    "근거가 부족하면 '조회 결과만으로는 판단할 수 없습니다'라고 말한다. "
                    "답변은 한국어로 짧게 작성하고, 핵심 항목은 bullet로 정리한다."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "question": question,
                        "query_title": query.title,
                        "rows": bounded_rows,
                    },
                    ensure_ascii=False,
                ),
            },
        ],
    )
    return response.output_text.strip()


def _extract_identifier(question: str) -> str | None:
    match = ASSET_OR_TAG_PATTERN.search(question.upper())
    return match.group(1) if match else None


def _sanitize_identifier(identifier: str | None) -> str:
    """LLM이 반환한 identifier를 asset/tag 패턴으로 재검증한다."""
    if not identifier:
        return ""
    match = ASSET_OR_TAG_PATTERN.search(identifier.upper())
    return match.group(1) if match else ""


def _load_json_object(text: str) -> dict[str, Any]:
    """LLM 출력에서 JSON object만 파싱한다."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            return {}
        data = json.loads(text[start : end + 1])
    return data if isinstance(data, dict) else {}


def _bound_row(row: dict[str, Any]) -> dict[str, Any]:
    """LLM에 넘길 row 값을 짧게 제한한다."""
    bounded: dict[str, Any] = {}
    for key, value in row.items():
        if isinstance(value, list):
            bounded[key] = [str(item)[:200] for item in value[:20]]
        elif value is None:
            bounded[key] = None
        else:
            bounded[key] = str(value)[:500]
    return bounded


def _format_row(row: dict[str, Any]) -> str:
    important_keys = (
        "asset_name",
        "event_date",
        "failure_mode",
        "severity",
        "action_date",
        "action_summary",
        "point_id",
        "criticality",
        "failure_count",
    )
    parts = [f"{key}={row[key]}" for key in important_keys if row.get(key) not in (None, "", [])]
    return ", ".join(parts) if parts else str(row)
