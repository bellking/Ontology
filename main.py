from __future__ import annotations

"""온톨로지 그래프 빌드 파이프라인의 CLI 진입점.

이 파일은 의도적으로 얇게 유지한다. 도메인 로직은 `ontology_agent.pipeline`에 두고,
여기서는 사용자가 입력한 command를 프로젝트 workflow 중 하나로 연결한다.

- preview-cypher: 샘플 데이터로 생성될 Neo4j Cypher를 미리 확인한다.
- export-rdf: 같은 canonical graph를 ontology 검토용 RDF/Turtle로 저장한다.
- load-neo4j: 환경 변수의 접속 정보를 이용해 고객사 Neo4j에 적재한다.
"""

import argparse
from pathlib import Path

from ontology_agent.agent.nl_query import ask_neo4j
from ontology_agent.pipeline import export_sample_rdf, load_sample_to_neo4j, preview_sample_cypher


def main() -> None:
    """CLI 인자를 파싱하고 요청된 그래프 작업으로 분기한다."""
    parser = argparse.ArgumentParser(description="Build refinery reliability ontology graph artifacts.")
    parser.add_argument(
        "command",
        choices=("export-rdf", "preview-cypher", "load-neo4j", "ask"),
        nargs="?",
        default="preview-cypher",
        help="실행할 파이프라인 작업. 기본값은 DB를 건드리지 않는 Cypher preview.",
    )
    parser.add_argument("question", nargs="*", help="ask 명령에서 사용할 자연어 질의입니다.")
    parser.add_argument("--output", default="ontology_graph.ttl", help="RDF Turtle output path.")
    parser.add_argument("--llm", action="store_true", help="ask 명령에서 ChatGPT LLM Harness를 사용합니다.")
    parser.add_argument("--llm-direct-cypher", action="store_true", help="ask 명령에서 LLM이 Cypher를 직접 생성하는 harness 모드를 사용합니다.")
    parser.add_argument("--model", default="gpt-4.1-mini", help="LLM Harness에서 사용할 OpenAI model입니다.")
    parser.add_argument("--harness-config", default="configs/llm_cypher_harness.json", help="LLM 직접 Cypher 모드의 harness 설정 파일입니다.")
    args = parser.parse_args()

    if args.command == "export-rdf":
        # RDF export는 Neo4j 적재 전에 class/property alignment를 검토할 때 유용하다.
        output_path = export_sample_rdf(Path(args.output))
        print(f"Exported RDF ontology graph to {output_path}")
    elif args.command == "load-neo4j":
        # loader는 NEO4J_* 환경 변수를 읽으므로 credential을 코드에 저장하지 않는다.
        load_sample_to_neo4j()
        print("Loaded sample ontology graph into Neo4j.")
    elif args.command == "ask":
        question = " ".join(args.question) or "중요도 높은 설비를 보여줘"
        try:
            query, _rows, answer = ask_neo4j(
                question,
                use_llm=args.llm,
                use_llm_direct_cypher=args.llm_direct_cypher,
                model=args.model,
                harness_path=Path(args.harness_config),
            )
        except RuntimeError as exc:
            print(f"질의 실패: {exc}")
            return
        print(answer)
        print("\n--- Cypher ---")
        print(query.cypher.strip())
    else:
        # preview는 실제 DB를 변경하지 않고 생성될 노드/관계를 검토하는 안전한 기본 모드다.
        print(preview_sample_cypher())


if __name__ == "__main__":
    main()
