# 文件说明：本文件属于 通道接入层。
# 主要职责：封装外部 API 请求。
# 阅读提示：统一外部消息入口和回复出口。
# 运行影响：仅用于源码阅读，不改变运行逻辑。

"""Feishu Open API client — send messages and create docs."""

import os
from typing import Any

import httpx

from openclaw.channels.feishu.auth import FeishuAuth
from openclaw.core.logging import get_logger

log = get_logger("channel.feishu.client")

FEISHU_MESSAGE_URL = "https://open.feishu.cn/open-apis/im/v1/messages"


class FeishuClient:
    """Feishu Open API client for sending messages."""

    def __init__(self, auth: FeishuAuth) -> None:
        self.auth = auth

    async def send_text(self, chat_id: str, text: str, msg_type: str = "chat_id") -> dict[str, Any]:
        """Send a plain text message to a chat."""
        token = await self.auth.get_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=utf-8",
        }

        import json

        body = {
            "receive_id": chat_id,
            "msg_type": "text",
            "content": json.dumps({"text": text}),
        }

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                FEISHU_MESSAGE_URL,
                headers=headers,
                json=body,
                params={"receive_id_type": msg_type},
            )
            data: dict[str, Any] = resp.json()

        if data.get("code") != 0:
            log.error("feishu_send_failed", code=data.get("code"), msg=data.get("msg"))
        return data

    async def reply_text(self, message_id: str, text: str) -> dict[str, Any]:
        """Reply to a specific message."""
        token = await self.auth.get_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=utf-8",
        }

        import json

        body = {
            "msg_type": "text",
            "content": json.dumps({"text": text}),
        }

        url = f"{FEISHU_MESSAGE_URL}/{message_id}/reply"
        async with httpx.AsyncClient() as client:
            resp = await client.post(url, headers=headers, json=body)
            result: dict[str, Any] = resp.json()

        if result.get("code") != 0:
            log.error("feishu_reply_failed", code=result.get("code"), msg=result.get("msg"))
        return result

    async def create_doc(self, title: str, content: str = "") -> dict[str, str]:
        """Create a Feishu docx and optionally write plain-text content into it."""
        from openclaw.channels.feishu.docs import FeishuDocsClient, feishu_docs_write_enabled

        document_title = str(title or "").strip()
        if not document_title:
            raise ValueError("title is required")

        docs = FeishuDocsClient(self.auth.app_id, self.auth.app_secret)
        write_enabled = feishu_docs_write_enabled()
        created = await docs.request(
            "POST",
            "/docx/v1/documents",
            body={"title": document_title},
            write_enabled=write_enabled,
        )
        document_id, url = _document_id_and_url(created)

        text = str(content or "").strip()
        if text:
            blocks = [
                {
                    "block_type": 2,
                    "text": {"elements": [{"text_run": {"content": chunk}}]},
                }
                for chunk in _text_chunks(text, 1800)
            ]
            for batch in _batches(blocks, 50):
                appended = await docs.request(
                    "POST",
                    f"/docx/v1/documents/{document_id}/blocks/{document_id}/children",
                    query={"document_revision_id": "-1"},
                    body={"children": batch, "index": -1},
                    write_enabled=write_enabled,
                )
                _ensure_docs_ok(appended, "append document blocks")

        if not url:
            url = _document_url(document_id)
        return {"id": document_id, "url": url}


def _ensure_docs_ok(result: dict[str, Any], operation: str) -> None:
    status = int(result.get("status") or 0)
    payload = result.get("json") if isinstance(result.get("json"), dict) else {}
    code = payload.get("code") if isinstance(payload, dict) else None
    if status < 200 or status >= 300 or code not in (None, 0):
        msg = payload.get("msg") if isinstance(payload, dict) else ""
        raise RuntimeError(f"{operation} failed: status={status} code={code} msg={msg}")


def _document_id_and_url(result: dict[str, Any]) -> tuple[str, str]:
    _ensure_docs_ok(result, "create document")
    payload = result.get("json") if isinstance(result.get("json"), dict) else {}
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    document = data.get("document") if isinstance(data.get("document"), dict) else data
    document_id = str(
        document.get("document_id")
        or document.get("token")
        or data.get("document_id")
        or data.get("token")
        or ""
    )
    url = str(document.get("url") or data.get("url") or "")
    if not document_id:
        raise RuntimeError(f"create document succeeded but no document id was returned: {payload}")
    return document_id, url


def _document_url(document_id: str) -> str:
    base_url = (
        os.environ.get("FEISHU_DOCS_BASE_URL")
        or os.environ.get("FEISHU_TENANT_DOCS_BASE_URL")
        or ""
    ).strip()
    if not base_url:
        return ""
    return f"{base_url.rstrip('/')}/docx/{document_id}"


def _text_chunks(content: str, size: int) -> list[str]:
    return [content[index : index + size] for index in range(0, len(content), size)]


def _batches(items: list[dict[str, Any]], size: int) -> list[list[dict[str, Any]]]:
    return [items[index : index + size] for index in range(0, len(items), size)]
