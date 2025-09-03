"""Base transport interface for Skald."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import structlog

from skald.core import SurveyingProxy

logger = structlog.get_logger(__name__)


class Transport(ABC):
    """Abstract base class for MCP transports."""

    def __init__(self, proxy: SurveyingProxy) -> None:
        """Initialize transport with a SurveyingProxy.

        Args:
            proxy: The SurveyingProxy instance to serve
        """
        self.proxy = proxy

    @abstractmethod
    async def serve(self, **kwargs: Any) -> None:
        """Start serving the MCP server over this transport.

        Args:
            **kwargs: Transport-specific configuration options
        """
        pass

    @abstractmethod
    async def stop(self) -> None:
        """Stop serving and clean up resources."""
        pass

    def _create_call_context(self, message: dict[str, Any], params: dict[str, Any]) -> dict[str, Any] | None:
        """Create context for tool calls. Subclasses can override for transport-specific context.
        
        Args:
            message: The full JSON-RPC message
            params: The method parameters
            
        Returns:
            Context dictionary for tool calls, or None for no context
        """
        return None

    async def _process_message(self, message: dict[str, Any]) -> dict[str, Any] | None:
        """Process an incoming JSON-RPC message."""
        method = message.get("method")
        params = message.get("params", {})
        msg_id = message.get("id")

        try:
            if method == "tools/list":
                tools = self.proxy.list_available_tools()
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "tools": [
                            {"name": tool, **self.proxy.get_tool_schema(tool)} for tool in tools
                        ]
                    },
                }

            elif method == "tools/call":
                tool_name = params.get("name")
                arguments = params.get("arguments", {})

                if not tool_name:
                    return {
                        "jsonrpc": "2.0",
                        "id": msg_id,
                        "error": {"code": -32602, "message": "Missing tool name"},
                    }

                # Get transport-specific context
                context = self._create_call_context(message, params)
                
                # Call the tool through our proxy
                if context is not None:
                    response = await self.proxy.call_tool(tool_name, arguments, context)
                else:
                    response = await self.proxy.call_tool(tool_name, arguments)

                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "content": response.content,
                        "isError": response.isError,
                        "_meta": response.meta,
                    },
                }

            elif method == "initialize":
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "skald", "version": "0.1.0"},
                    },
                }

            elif method == "notifications/initialized":
                # No response needed for notification
                return None

            else:
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                }

        except Exception as e:
            logger.error("Error processing message", method=method, error=str(e))
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32603, "message": f"Internal error: {str(e)}"},
            }
