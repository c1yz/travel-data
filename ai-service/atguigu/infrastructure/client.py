from typing import Any

import httpx

from atguigu.common.settings import get_settings


class EcommerceClient:

    def __init__(self, access_token: str):
        self.access_token = access_token
        self.settings = get_settings()

    async def get_json(
        self,
        resource_path: str,
        query_params: dict[str, Any] | None = None,
        unwrap_list: bool = False
    ) -> dict[str, Any]:
        """发送只读请求并返回 JSON 响应数据"""

        # 1. 构建请求接口地址
        request_url = f"{self.settings.travel_base_url}{resource_path}"

        # 2. 构建请求头
        request_headers = {
            "Authorization": f"Bearer {self.access_token}",
        }

        # 3. 构建客户端
        async with httpx.AsyncClient(
                timeout=self.settings.travel_timeout_seconds,
                trust_env=False  # 忽略环境变量中的代理设置
        ) as http_client:
            # 3.1 发送请求获取数据
            response = await http_client.get(
                request_url,
                headers=request_headers,
                params=query_params
            )

            try:
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                detail = exc.response.text
                try:
                    body = exc.response.json()
                    detail = body.get("message") or body.get("detail") or detail
                except ValueError:
                    pass
                raise RuntimeError(
                    f"travel-service 返回 {exc.response.status_code}: {detail}"
                ) from exc


            # 3.2 返回接口数据
            body = response.json()
            if unwrap_list:
                data = body.get("data")
                if isinstance(data, dict):
                    body["data"] = data.get("list") or []
            return body
