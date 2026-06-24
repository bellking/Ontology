from __future__ import annotations

"""Reliability/Maintenance Ontology Graph 질의 화면.

Streamlit으로 실행합니다.

    uv run streamlit run app.py

이 화면은 Neo4j에 적재된 ontology graph를 자연어로 조회하기 위한 얇은 UI입니다.
"""

import pandas as pd
import streamlit as st
from pathlib import Path

from ontology_agent.agent.nl_query import ask_neo4j, build_query
from ontology_agent.config import Neo4jSettings
from ontology_agent.pipeline import load_sample_to_neo4j, preview_sample_cypher


st.set_page_config(page_title="Ontology Reliability Agent", layout="wide")

st.title("Reliability / Maintenance Ontology Agent")

with st.sidebar:
    st.header("Neo4j 연결")
    uri = st.text_input("URI", value=Neo4jSettings.uri)
    user = st.text_input("User", value=Neo4jSettings.user)
    password = st.text_input("Password", value=Neo4jSettings.password, type="password")
    database = st.text_input("Database", value=Neo4jSettings.database)
    settings = Neo4jSettings(uri=uri, user=user, password=password, database=database)

    st.divider()
    st.header("질의 방식")
    query_mode = st.radio(
        "자연어 처리 방식",
        options=("Rule 기반", "ChatGPT LLM Harness", "LLM 직접 Cypher"),
        help="LLM 직접 Cypher는 ChatGPT가 Cypher를 생성하지만, configs/llm_cypher_harness.json 검증을 통과한 읽기 전용 쿼리만 실행합니다.",
    )
    model = st.text_input("OpenAI model", value="gpt-4.1-mini", disabled=query_mode == "Rule 기반")
    harness_path = st.text_input(
        "Direct Cypher Harness",
        value="configs/llm_cypher_harness.json",
        disabled=query_mode != "LLM 직접 Cypher",
    )
    openai_api_key = st.text_input(
        "OpenAI API Key",
        value="",
        type="password",
        disabled=query_mode == "Rule 기반",
        help="비워두면 OPENAI_API_KEY 환경 변수를 사용합니다.",
    )

    st.caption(
        "Harness: template 모드에서는 LLM이 Cypher를 만들 수 없고, direct 모드에서는 read-only/allowed schema/limit 검증을 통과한 Cypher만 실행합니다."
    )

    st.divider()
    if st.button("샘플 데이터 Neo4j 적재", use_container_width=True):
        try:
            load_sample_to_neo4j(settings=settings)
            st.success("샘플 ontology graph를 Neo4j에 적재했습니다.")
        except Exception as exc:
            st.error(f"적재 실패: {exc}")

    with st.expander("생성 Cypher 미리보기"):
        st.code(preview_sample_cypher(limit=8), language="cypher")

examples = [
    "중요도 높은 설비를 보여줘",
    "P-101A 장애이력 알려줘",
    "A-001001 조치이력은?",
    "E-201 RTDB 측정 신호 보여줘",
    "반복 장애가 많은 bad actor 설비는?",
]

question = st.text_input(
    "자연어 질의",
    value=examples[1],
    placeholder="예: P-101A 장애이력과 조치이력을 알려줘",
)

cols = st.columns([1, 1, 1, 1, 1])
for idx, example in enumerate(examples):
    if cols[idx].button(example, use_container_width=True):
        question = example

if st.button("질의 실행", type="primary"):
    query = build_query(question)
    try:
        use_llm = query_mode == "ChatGPT LLM Harness"
        use_llm_direct_cypher = query_mode == "LLM 직접 Cypher"
        query, rows, answer = ask_neo4j(
            question,
            settings=settings,
            use_llm=use_llm,
            use_llm_direct_cypher=use_llm_direct_cypher,
            openai_api_key=openai_api_key or None,
            model=model,
            harness_path=Path(harness_path),
        )
        st.subheader("답변")
        st.markdown(answer.replace("\n", "  \n"))

        st.subheader("결과")
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

        with st.expander("실행된 Cypher"):
            st.code(query.cypher.strip(), language="cypher")
            st.json(query.params)
    except Exception as exc:
        st.error(f"질의 실패: {exc}")
        with st.expander("생성된 Cypher 확인"):
            st.code(query.cypher.strip(), language="cypher")
            st.json(query.params)
