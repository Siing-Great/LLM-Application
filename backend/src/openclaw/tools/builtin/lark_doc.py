# 文件说明：本文件属于 工具系统层。
# 主要职责：实现 lark doc 相关能力。
# 阅读提示：注册、执行和限制工具调用。
# 运行影响：仅用于源码阅读，不改变运行逻辑。

"""tools/builtin/lark_doc.py — 一个全新的工具文件。"""

import os
from typing import Any

from openclaw.channels.feishu.auth import FeishuAuth
from openclaw.channels.feishu.client import FeishuClient
from openclaw.tools.types import ToolDefinition


# 注意：这个工具复用了 channels/feishu/ 里已有的 FeishuClient
# 但它本身定义在 tools/builtin/ 里 — 它是工具，不是渠道
async def _handler(params: dict[str, Any], context: Any = None) -> dict[str, Any]:
    title = params.get("title", "")
    content = params.get("content", "")

    app_id = os.environ.get("FEISHU_APP_ID", "")
    app_secret = os.environ.get("FEISHU_APP_SECRET", "")
    if not app_id or not app_secret:
        raise RuntimeError("FEISHU_APP_ID and FEISHU_APP_SECRET are required")

    auth = FeishuAuth(app_id=app_id, app_secret=app_secret)
    client = FeishuClient(auth)
    doc = await client.create_doc(title=title, content=content)
    return {"doc_id": doc["id"], "url": doc["url"]}


def create_lark_doc_tool() -> ToolDefinition:
    return ToolDefinition(
        name="create_lark_doc",  # 模型看到的名字
        description="在飞书云文档里创建一个新文档，返回文档 URL。",
        input_schema={
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "文档标题"},
                "content": {"type": "string", "description": "Markdown 内容"},
            },
            "required": ["title"],
        },
        handler=_handler,
    )
