"""Command-line interface for Skald."""

from __future__ import annotations

import asyncio
import sys
from typing import Any, Dict, Optional

import click
import structlog

from skald.core import SurveyingProxy
from skald.transport.stdio import StdioTransport
from skald.transport.tcp import TCPTransport

logger = structlog.get_logger(__name__)


class DummyMCPServer:
    """Dummy MCP server for testing and demonstration."""
    
    def __init__(self) -> None:
        self.tools = {
            "echo": {
                "description": "Echo back the input text",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string", "description": "Text to echo"}
                    },
                    "required": ["text"]
                }
            },
            "math.add": {
                "description": "Add two numbers",
                "inputSchema": {
                    "type": "object", 
                    "properties": {
                        "a": {"type": "number", "description": "First number"},
                        "b": {"type": "number", "description": "Second number"}
                    },
                    "required": ["a", "b"]
                }
            }
        }
    
    def list_tools(self) -> list[str]:
        """List available tools."""
        return list(self.tools.keys())
    
    def get_tool_schema(self, tool_name: str) -> Dict[str, Any]:
        """Get schema for a tool."""
        return self.tools.get(tool_name, {})
    
    async def call_tool(self, name: str, arguments: Dict[str, Any]) -> Any:
        """Call a tool."""
        if name == "echo":
            text = arguments.get("text", "")
            return MockMCPResponse([{"type": "text", "text": f"Echo: {text}"}])
        
        elif name == "math.add":
            a = arguments.get("a", 0)
            b = arguments.get("b", 0)
            result = a + b
            return MockMCPResponse([{"type": "text", "text": f"{a} + {b} = {result}"}])
        
        else:
            raise ValueError(f"Unknown tool: {name}")


class MockMCPResponse:
    """Mock MCP response for testing."""
    
    def __init__(self, content: list[Dict[str, Any]], is_error: bool = False) -> None:
        self.content = content
        self.isError = is_error
        self.meta: Dict[str, Any] = {}


@click.group()
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose logging")
def main(verbose: bool) -> None:
    """Skald MCP feedback adapter."""
    # Configure logging
    log_level = "DEBUG" if verbose else "INFO"
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            structlog.processors.JSONRenderer()
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )


@main.command()
@click.option("--store", default="sqlite:///skald_demo.db", 
              help="Storage backend (default: sqlite:///skald_demo.db)")
@click.option("--ttl-hours", default=24, help="TTL for data in hours")
@click.option("--sample-rate", default=0.1, help="Sampling rate for neutral calls")
def stdio(store: str, ttl_hours: int, sample_rate: float) -> None:
    """Run Skald over standard I/O."""
    async def run_stdio() -> None:
        # Create dummy upstream server
        upstream = DummyMCPServer()
        
        # Create surveying proxy
        proxy = SurveyingProxy(
            upstream=upstream,
            store=store,
            ttl_hours=ttl_hours,
            sample_neutral=sample_rate
        )
        
        # Create and start transport
        transport = StdioTransport(proxy)
        
        try:
            await transport.serve()
        except KeyboardInterrupt:
            logger.info("Shutting down stdio transport")
        finally:
            await transport.stop()
    
    asyncio.run(run_stdio())


@main.command()
@click.option("--host", default="localhost", help="Host to bind to")
@click.option("--port", default=8765, help="Port to bind to")
@click.option("--store", default="sqlite:///skald_demo.db",
              help="Storage backend (default: sqlite:///skald_demo.db)")
@click.option("--ttl-hours", default=24, help="TTL for data in hours")
@click.option("--sample-rate", default=0.1, help="Sampling rate for neutral calls")
def tcp(host: str, port: int, store: str, ttl_hours: int, sample_rate: float) -> None:
    """Run Skald over TCP."""
    async def run_tcp() -> None:
        # Create dummy upstream server
        upstream = DummyMCPServer()
        
        # Create surveying proxy
        proxy = SurveyingProxy(
            upstream=upstream,
            store=store,
            ttl_hours=ttl_hours,
            sample_neutral=sample_rate
        )
        
        # Create and start transport
        transport = TCPTransport(proxy)
        
        try:
            await transport.serve(host=host, port=port)
        except KeyboardInterrupt:
            logger.info("Shutting down TCP transport")
        finally:
            await transport.stop()
    
    asyncio.run(run_tcp())


@main.command()
@click.option("--store", default="sqlite:///skald_demo.db",
              help="Storage backend to query")
@click.option("--agent-id", help="Filter by agent ID")
@click.option("--tool-name", help="Filter by tool name") 
@click.option("--limit", default=10, help="Maximum results to show")
def query(store: str, agent_id: Optional[str], tool_name: Optional[str], limit: int) -> None:
    """Query stored feedback data."""
    async def run_query() -> None:
        from skald.storage.sqlite import SQLiteStorage
        
        # Extract database path from store string
        if store.startswith("sqlite:///"):
            db_path = store[10:]
        else:
            click.echo(f"Unsupported store format: {store}")
            sys.exit(1)
        
        storage = SQLiteStorage(db_path)
        await storage.initialize()
        
        try:
            # Query tool runs
            runs = await storage.list_tool_runs(
                agent_id=agent_id,
                tool_name=tool_name,
                limit=limit
            )
            
            click.echo(f"Found {len(runs)} tool runs:")
            click.echo()
            
            for run in runs:
                click.echo(f"Trace ID: {run.trace_id}")
                click.echo(f"  Agent: {run.agent_id}")
                click.echo(f"  Tool: {run.tool_name}")
                click.echo(f"  Status: {run.status.value}")
                click.echo(f"  Latency: {run.latency_ms:.2f}ms")
                click.echo(f"  Output size: {run.output_bytes} bytes")
                click.echo(f"  Invite feedback: {run.invite_feedback}")
                click.echo(f"  Timestamp: {run.timestamp}")
                
                # Check if feedback exists
                feedback = await storage.get_feedback(run.trace_id)
                if feedback:
                    click.echo(f"  Feedback: {feedback.helpfulness}/5 helpfulness, " +
                             f"{feedback.fit}/5 fit, {feedback.clarity}/5 clarity")
                    if feedback.suggestions:
                        click.echo(f"  Suggestions: {', '.join(feedback.suggestions)}")
                
                click.echo()
        
        finally:
            await storage.close()
    
    asyncio.run(run_query())


@main.command()
@click.option("--store", default="sqlite:///skald_demo.db",
              help="Storage backend to clean up")
@click.option("--ttl-hours", default=24, help="TTL for data in hours")
def cleanup(store: str, ttl_hours: int) -> None:
    """Clean up expired data."""
    async def run_cleanup() -> None:
        from skald.storage.sqlite import SQLiteStorage
        
        # Extract database path from store string
        if store.startswith("sqlite:///"):
            db_path = store[10:]
        else:
            click.echo(f"Unsupported store format: {store}")
            sys.exit(1)
        
        storage = SQLiteStorage(db_path)
        await storage.initialize()
        
        try:
            deleted_count = await storage.cleanup_expired(ttl_hours)
            click.echo(f"Deleted {deleted_count} expired records")
        finally:
            await storage.close()
    
    asyncio.run(run_cleanup())


if __name__ == "__main__":
    main()