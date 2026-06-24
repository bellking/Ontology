from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Neo4jSettings:
    """Neo4j 접속 설정.

    실제 고객사 환경에서는 소스 코드에 계정 정보를 저장하지 않고
    NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, NEO4J_DATABASE 환경 변수로 주입한다.
    """

    # 로컬 개발용 기본값이다. 운영 환경에서는 반드시 환경 변수로 덮어쓴다.
    uri: str = "bolt://localhost:7687"
    user: str = "neo4j"
    password: str = "12345678"
    database: str = "neo4j"

    @classmethod
    def from_env(cls) -> "Neo4jSettings":
        """환경 변수에서 Neo4j 접속 정보를 읽고, 없으면 기본값을 사용한다."""
        return cls(
            uri=os.getenv("NEO4J_URI", cls.uri),
            user=os.getenv("NEO4J_USER", cls.user),
            password=os.getenv("NEO4J_PASSWORD", cls.password),
            database=os.getenv("NEO4J_DATABASE", cls.database),
        )
