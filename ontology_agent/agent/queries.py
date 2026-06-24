from __future__ import annotations


# 중요 설비의 failure mode, 측정 신호, 작업오더 이력을 한 번에 가져오는 컨텍스트 쿼리.
# Agent가 "이 설비가 왜 중요하고 어떤 리스크가 있는가"를 답할 때 사용한다.
CRITICAL_ASSET_CONTEXT = """
MATCH (a:Asset)-[:HAS_FAILURE_MODE]->(fm:FailureMode)
OPTIONAL MATCH (a)-[:MEASURED_BY]->(mp:MeasurementPoint)
OPTIONAL MATCH (a)<-[:HAS_ASSET]-(wo:WorkOrder)
RETURN a.entity_id AS asset, a.criticality AS criticality,
       collect(DISTINCT fm.name) AS failure_modes,
       collect(DISTINCT mp.name) AS signals,
       collect(DISTINCT wo.work_order_id) AS work_orders
ORDER BY criticality DESC
"""


# 작업오더가 많이 발생한 설비를 bad actor 후보로 찾는 쿼리.
# 실제 운영에서는 기간 조건, work order type, downtime/cost 속성을 추가하는 것이 좋다.
BAD_ACTOR_CANDIDATES = """
MATCH (a:Asset)<-[:HAS_ASSET]-(wo:WorkOrder)
WITH a, count(wo) AS work_order_count
OPTIONAL MATCH (a)-[:HAS_FAILURE_MODE]->(fm:FailureMode)
RETURN a.entity_id AS asset, work_order_count, collect(DISTINCT fm.name) AS failure_modes
ORDER BY work_order_count DESC
LIMIT 25
"""


# 특정 asset_id에 대해 failure mode, 대응 정비 활동, 관련 measurement point를 모으는 쿼리.
# Agent가 "어떤 정비 조치를 추천할까"를 판단할 때 RAG 컨텍스트로 사용할 수 있다.
MAINTENANCE_RECOMMENDATION_CONTEXT = """
MATCH (a:Asset {entity_id: $asset_id})
OPTIONAL MATCH (a)-[:HAS_FAILURE_MODE]->(fm:FailureMode)
OPTIONAL MATCH (fm)-[:MITIGATED_BY]->(ma:MaintenanceActivity)
OPTIONAL MATCH (a)-[:MEASURED_BY]->(mp:MeasurementPoint)
RETURN a, collect(DISTINCT fm) AS failure_modes,
       collect(DISTINCT ma) AS maintenance_activities,
       collect(DISTINCT mp) AS measurement_points
"""
