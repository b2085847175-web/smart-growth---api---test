from typing import Any, Dict

from common.http_client import http_client


class AIQualityInspectionAPI:
    """AI 质检洞察列表接口。"""

    def __init__(self, client=None) -> None:
        self.http_client = client or http_client

    def get_insight_list(
        self,
        shop_ids: Any,
        start_time: Any,
        end_time: Any,
        page: Any = 1,
        page_size: Any = 10,
    ) -> Dict[str, Any]:
        payload = {
            "shop_ids": shop_ids,
            "page": page,
            "page_size": page_size,
            "start_time": start_time,
            "end_time": end_time,
        }
        response = self.http_client.post("/api/ai-quality-inspection/list", json=payload)
        data = response.json()
        body = data.get("data") if isinstance(data.get("data"), dict) else {}
        return {
            "status_code": response.status_code,
            "payload": payload,
            "data": data,
            "code": data.get("code"),
            "message": data.get("message") or data.get("msg"),
            "total": body.get("total"),
            "page": body.get("page"),
            "page_size": body.get("pageSize"),
            "records": body.get("list") or [],
        }


ai_quality_inspection_api = AIQualityInspectionAPI()
