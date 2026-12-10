from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from schedurly_api import build_post_body, resolve_idempotency_key, respond


class CreateDraftTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        body = build_post_body(tool_parameters, schedule=False)
        key = resolve_idempotency_key(tool_parameters.get("idempotency_key"))
        yield from respond(self, lambda client: client.create_post(body, key))
