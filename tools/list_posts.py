from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from schedurly_api import respond


class ListPostsTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        limit = tool_parameters.get("limit")
        before = tool_parameters.get("before")
        yield from respond(self, lambda client: client.list_posts(limit, before))
