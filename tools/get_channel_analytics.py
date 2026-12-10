from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from schedurly_api import parse_range, respond


class GetChannelAnalyticsTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        channel_id = tool_parameters.get("channel_id")
        days = parse_range(tool_parameters.get("range"))
        yield from respond(self, lambda client: client.get_channel_analytics(channel_id, days))
