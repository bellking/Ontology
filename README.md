<!-- 이 README는 프로젝트 구조, 실행 방법, 확장 방향을 설명하는 사용자 문서입니다. -->

# Ontology Agent

ISO 15926 Part 2/4, CFIHOS, ISO 14224의 개념을 직접 복제하지 않고 참조 정렬(alignment)하는 방식으로 정유/석유화학 설비의 Reliability/Maintenance 온톨로지 그래프를 만드는 Python 프로젝트입니다.

## 목표 아키텍처

1. **Extraction Layer**
   - P&ID: 태그, 라인, 연결 관계, 시스템 경계
   - EAM: 자산, 기능 위치, 작업오더, 정비전략, 중요도
   - RTDB: historian point, 측정 단위, 신호 타입
   - 장애이력: failure event, failure mode, downtime, root cause
   - 조치이력: work order, corrective/preventive action, result, follow-up
   - 비정형 데이터: Datasheet, Manual, RCA/Inspection Report에서 추출한 failure mode와 maintenance activity

2. **Mapping Layer**
   - `configs/mapping_rules.json`에서 원천 필드를 canonical entity/relationship로 변환합니다.
   - 고객사별 필드명 차이는 코드 수정 대신 mapping rule 교체로 처리합니다.

3. **Ontology Layer**
   - `ontology_agent/ontology.py`에 core class/property와 표준 참조 alignment를 둡니다.
   - ISO 15926 Part 2의 physical object 관점, CFIHOS handover 관점, ISO 14224 reliability taxonomy 관점을 함께 연결합니다.

4. **Graph Layer**
   - RDF/Turtle export: ontology QA와 표준 alignment 검토용
   - Neo4j Cypher/loader: Client 현장 Neo4j Graph 적재용

5. **Agent Layer**
   - Maintenance/Reliability Agent가 사용할 Cypher context query를 제공합니다.
   - 자연어 질의를 사전 정의된 안전한 Cypher query로 라우팅합니다.

6. **UI Layer**
   - Streamlit 화면에서 샘플 데이터 적재, 자연어 질의, 결과 표, 실행 Cypher를 확인합니다.

## 빠른 실행

```bash
uv run pytest
uv run python main.py preview-cypher
uv run python main.py export-rdf --output ontology_graph.ttl
```

Neo4j에 샘플 그래프를 적재하려면:

```bash
export NEO4J_URI=bolt://localhost:7687
export NEO4J_USER=neo4j
export NEO4J_PASSWORD=your-password
export NEO4J_DATABASE=neo4j
uv run python main.py load-neo4j
```

자연어 질의 CLI:

```bash
uv run python main.py ask "P-101A 장애이력 알려줘"
uv run python main.py ask "반복 장애가 많은 bad actor 설비는?"
uv run python main.py ask --llm "P-101A의 최근 고장과 후속 조치 요약해줘"
uv run python main.py ask --llm-direct-cypher "장애 downtime 합계가 큰 설비를 보여줘"
```

화면 실행:

```bash
uv run streamlit run app.py
```

## 주요 파일

- `configs/mapping_rules.json`: P&ID/EAM/RTDB/문서 추출 결과를 ontology graph로 바꾸는 규칙
- `data/samples/`: 샘플 원천 데이터
- `data/samples/failure_history.csv`: 장애/고장 이벤트 이력
- `data/samples/action_history.csv`: 조치/정비 실행 이력
- `ontology_agent/extraction/`: CSV/JSON 추출 어댑터
- `ontology_agent/mapping/`: canonical graph 매핑 엔진
- `ontology_agent/graph/`: RDF export와 Neo4j loader
- `ontology_agent/agent/queries.py`: Reliability/Maintenance Agent용 고정 조회 쿼리
- `ontology_agent/agent/nl_query.py`: 자연어 질의를 Cypher로 라우팅하고 답변을 요약하는 모듈. 옵션으로 ChatGPT LLM Harness 사용 가능
- `app.py`: 자연어 질의 Streamlit 화면

## ChatGPT LLM Harness

기본 질의는 rule-based로 동작합니다. 더 일반적인 자연어 질문을 받고 싶으면 UI에서 `ChatGPT LLM Harness`를 선택하거나 CLI에서 `--llm`을 사용합니다.

Hallucination을 줄이기 위해 다음 제약을 둡니다.

- LLM은 Cypher를 직접 생성하지 않습니다.
- LLM은 `bad_actor`, `critical_assets`, `rtdb_signals`, `action_history`, `failure_history`, `asset_summary` 중 하나만 선택합니다.
- 실제 Cypher는 코드에 저장된 whitelist template에서만 생성됩니다.
- asset/tag identifier는 정규식으로 재검증합니다.
- LLM 답변은 Neo4j 조회 결과 rows만 근거로 생성합니다.
- 조회 결과에 없는 원인, 수치, 권고는 말하지 않도록 system prompt로 제한합니다.

API key는 `OPENAI_API_KEY` 환경 변수 또는 Streamlit sidebar 입력값으로 제공합니다.

## LLM 직접 Cypher 모드

더 자유로운 질문을 위해 ChatGPT가 Cypher를 직접 생성하는 실행 옵션도 제공합니다.

```bash
uv run python main.py ask --llm-direct-cypher "criticality 5 설비의 장애와 조치 이력을 함께 보여줘"
```

이 모드는 [configs/llm_cypher_harness.json](configs/llm_cypher_harness.json)을 사용해 실행 전 검증을 수행합니다.

- 단일 statement만 허용합니다.
- `MATCH`, `OPTIONAL MATCH`, `WITH`로 시작하는 읽기 쿼리만 허용합니다.
- `CREATE`, `MERGE`, `DELETE`, `SET`, `REMOVE`, `DROP`, `LOAD CSV`, `CALL`, `APOC`, `DBMS`를 차단합니다.
- 허용된 label과 relationship type만 사용할 수 있습니다.
- `LIMIT`이 없으면 자동으로 추가하고, 너무 큰 LIMIT은 `max_rows`로 낮춥니다.

운영 환경에서는 ontology schema 변경에 맞춰 `allowed_labels`, `allowed_relationship_types`, `schema_description`을 함께 갱신하세요.

## 확장 방향

- P&ID 도면에서 OCR/vision으로 뽑은 태그 후보를 `pid` source record로 연결
- EAM은 SAP PM, Maximo, Hexagon 등에서 추출한 asset/work order export로 교체
- RTDB는 PI/AVEVA, Aspen IP.21, Honeywell PHD connector의 point metadata로 교체
- 장애/조치 이력은 SAP PM notification, Maximo failure report, work order completion text로 교체
- 문서는 LLM extraction 결과를 `document_facts.json`과 같은 fact list로 저장
- ISO 15926 Part 4/CFIHOS/ISO 14224의 회사 승인 reference data URI를 `ontology.py` alignment에 추가

## TechDoc LLM Wiki 프로젝트

사내 게시판, 첨부, NAS, Word, PDF, PPT 등 다양한 기술문서에서 추출된 텍스트를 표준용어 기반으로 정규화하는 별도 프로젝트 모듈도 포함되어 있습니다.

목표:

- 같은 의미의 다른 표현을 canonical term으로 표준화
- 원문과 표준화 문서를 함께 보존
- 문서별 표준용어 매칭과 provenance 확인
- 향후 통합문서관리 시스템, RAG index, 온톨로지 연결을 위한 JSONL export

샘플 데이터:

- `data/techdocs/raw/`: 게시판/NAS/Word/PDF/PPT 추출 텍스트 샘플
- `configs/techdoc_wiki/standard_terms.csv`: 표준용어, synonym, domain, owner, status 관리

CLI:

```bash
uv run python techdoc_wiki_cli.py preview
uv run python techdoc_wiki_cli.py export --output data/techdocs/processed/normalized_docs.jsonl
```

화면:

```bash
uv run streamlit run techdoc_wiki_app.py
```

LLM Wiki 권장 구조:

- Source Adapter: 게시판, 첨부, NAS, Word, PDF, PPT 수집
- Extraction Filter: OCR/parser/metadata 추출
- Normalization Filter: 공백/인코딩/문장 정리
- Standard Term Wiki: 표준용어, 동의어, 담당자, 승인 상태
- Human Review UI: 원문/표준화 비교, 검색, 용어 승인
- Export Layer: JSONL, 향후 DMS/RAG/Ontology 연계
