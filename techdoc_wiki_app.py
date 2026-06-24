from __future__ import annotations

"""기술문서 LLM Wiki 변환/표준용어 관리 화면.

실행:

    uv run streamlit run techdoc_wiki_app.py
"""

from pathlib import Path

import pandas as pd
import streamlit as st

from techdoc_wiki.export import export_jsonl
from techdoc_wiki.pipeline import build_wiki_docs
from techdoc_wiki.search import document_rows, search_documents, term_rows
from techdoc_wiki.terms import load_standard_terms, save_standard_terms
from techdoc_wiki.models import StandardTerm


RAW_DIR = Path("data/techdocs/raw")
TERMS_PATH = Path("configs/techdoc_wiki/standard_terms.csv")
EXPORT_PATH = Path("data/techdocs/processed/normalized_docs.jsonl")


st.set_page_config(page_title="TechDoc LLM Wiki", layout="wide")
st.title("TechDoc LLM Wiki")

with st.sidebar:
    st.header("입력 설정")
    raw_dir = Path(st.text_input("원천 문서 폴더", value=str(RAW_DIR)))
    terms_path = Path(st.text_input("표준용어 사전", value=str(TERMS_PATH)))
    export_path = Path(st.text_input("Export JSONL", value=str(EXPORT_PATH)))
    st.caption("이번 버전은 게시판/NAS/Word/PDF/PPT에서 추출된 텍스트를 샘플 파일로 사용합니다.")

docs = build_wiki_docs(raw_dir=raw_dir, terms_path=terms_path)
terms = load_standard_terms(terms_path)

metric_cols = st.columns(4)
metric_cols[0].metric("문서 수", len(docs))
metric_cols[1].metric("표준용어 수", len(terms))
metric_cols[2].metric("매칭 수", sum(len(doc.term_matches) for doc in docs))
metric_cols[3].metric("원천 Format", len({doc.format for doc in docs}))

tab_docs, tab_terms, tab_export, tab_arch = st.tabs(["문서 조회", "표준용어 관리", "변환 Export", "아키텍처"])

with tab_docs:
    query = st.text_input("문서/용어 검색", placeholder="예: P-101A, 누유, fouling, 작업오더, vibration")
    filtered_docs = search_documents(docs, query)
    st.dataframe(pd.DataFrame(document_rows(filtered_docs)), use_container_width=True, hide_index=True)

    if filtered_docs:
        selected_id = st.selectbox("문서 선택", [doc.source_id for doc in filtered_docs])
        selected = next(doc for doc in filtered_docs if doc.source_id == selected_id)

        st.subheader(selected.title)
        info_cols = st.columns(4)
        info_cols[0].write(f"source: `{selected.source_type}`")
        info_cols[1].write(f"format: `{selected.format}`")
        info_cols[2].write(f"id: `{selected.source_id}`")
        info_cols[3].write(f"path: `{selected.path}`")

        left, right = st.columns(2)
        with left:
            st.markdown("#### 원문 추출 텍스트")
            st.text_area("original", value=selected.original_text, height=260, label_visibility="collapsed")
        with right:
            st.markdown("#### 표준화 텍스트")
            st.text_area("normalized", value=selected.normalized_text, height=260, label_visibility="collapsed")

        st.markdown("#### 표준용어 매칭")
        st.dataframe(pd.DataFrame(term_rows([selected])), use_container_width=True, hide_index=True)

with tab_terms:
    st.markdown("표준용어는 사람이 승인한 canonical term과 synonym을 관리하는 기준 데이터입니다.")
    term_df = pd.DataFrame(
        [
            {
                "canonical_term": term.canonical_term,
                "term_type": term.term_type,
                "definition": term.definition,
                "synonyms": "|".join(term.synonyms),
                "domain": term.domain,
                "owner": term.owner,
                "status": term.status,
            }
            for term in terms
        ]
    )
    edited_df = st.data_editor(term_df, num_rows="dynamic", use_container_width=True)
    if st.button("표준용어 저장", type="primary"):
        edited_terms = [
            StandardTerm(
                canonical_term=str(row["canonical_term"]),
                term_type=str(row["term_type"]),
                definition=str(row["definition"]),
                synonyms=tuple(part.strip() for part in str(row["synonyms"]).split("|") if part.strip()),
                domain=str(row["domain"]),
                owner=str(row["owner"]),
                status=str(row["status"]),
            )
            for row in edited_df.to_dict("records")
            if str(row.get("canonical_term", "")).strip()
        ]
        save_standard_terms(edited_terms, terms_path)
        st.success("표준용어 사전을 저장했습니다. 화면을 새로고침하면 재적용됩니다.")

with tab_export:
    st.markdown("정규화 문서를 JSONL로 내보내면 향후 통합문서관리, RAG index, 온톨로지 적재 파이프라인에서 재사용할 수 있습니다.")
    if st.button("JSONL Export 생성", type="primary"):
        path = export_jsonl(docs, export_path)
        st.success(f"Export 완료: {path}")
    st.code(str(export_path), language="text")
    st.dataframe(pd.DataFrame(term_rows(docs)), use_container_width=True, hide_index=True)

with tab_arch:
    st.markdown(
        """
### LLM Wiki를 쓰는 것이 좋은가?

좋습니다. 단, LLM Wiki는 단순 문서 요약 저장소가 아니라 **표준용어 사전 + 동의어 관리 + 원문 provenance + 정규화 문서 + AI용 chunk**를 함께 관리하는 계층이어야 합니다.

### 권장 아키텍처

1. Source Adapter: 게시판, 첨부, NAS, Word, PDF, PPT 수집
2. Extraction Filter: OCR/parser/metadata 추출
3. Normalization Filter: 공백/인코딩/문장 정리, boilerplate 제거
4. Standard Term Wiki: canonical term, synonym, owner, approval status
5. Document Normalizer: 문서 내 표현을 표준용어로 매핑
6. Human Review UI: 검색, 원문/표준화 비교, 용어 승인
7. Export Layer: JSONL, 향후 RAG vector index, 통합문서관리, 온톨로지 연결

### 향후 확장

- LLM으로 신규 용어 후보와 synonym 후보 추천
- 문서 chunk별 embedding 생성 및 RAG 질의
- 표준용어를 ontology class/property/individual 후보로 연결
- DMS 문서 ID와 ontology graph node 간 provenance edge 생성
"""
    )
