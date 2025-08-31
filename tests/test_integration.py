"""Integration tests for Skald."""

import pytest
import tempfile
import os
import asyncio
from pathlib import Path
from unittest.mock import AsyncMock

from skald.core import SurveyingProxy
from skald.schema.models import FeedbackReport, MCPResponse


class MockMCPServer:
    """Mock MCP server for testing."""
    
    def __init__(self):
        self.tools = {
            "echo": {
                "description": "Echo back the input",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string"}
                    }
                }
            }
        }
    
    def list_tools(self):
        return list(self.tools.keys())
    
    def get_tool_schema(self, tool_name: str):
        return self.tools.get(tool_name, {})
    
    async def call_tool(self, name: str, arguments: dict):
        if name == "echo":
            text = arguments.get("text", "")
            return MockMCPResponse([{"type": "text", "text": f"Echo: {text}"}])
        else:
            raise ValueError(f"Unknown tool: {name}")


class MockMCPResponse:
    """Mock MCP response."""
    
    def __init__(self, content, is_error=False, meta=None):
        self.content = content
        self.isError = is_error
        self.meta = meta or {}


@pytest.fixture
async def surveying_proxy():
    """Create a SurveyingProxy for testing."""
    # Create temporary database
    temp_dir = tempfile.mkdtemp()
    db_path = Path(temp_dir) / "test.db"
    store = f"sqlite:///{db_path}"
    
    # Create mock upstream server
    upstream = MockMCPServer()
    
    # Create proxy
    proxy = SurveyingProxy(
        upstream=upstream,
        store=store,
        sample_neutral=1.0  # Always invite feedback for testing
    )
    
    await proxy.initialize()
    
    yield proxy
    
    await proxy.close()
    
    # Cleanup
    if db_path.exists():
        os.unlink(db_path)
    os.rmdir(temp_dir)


class TestSurveyingProxyIntegration:
    """Integration tests for SurveyingProxy."""
    
    async def test_tool_call_with_metadata(self, surveying_proxy):
        """Test that tool calls return proper metadata."""
        # Call a tool through the proxy
        response = await surveying_proxy.call_tool(
            "echo",
            {"text": "hello world"},
            {"agent_id": "test-agent"}
        )
        
        # Check response structure
        assert isinstance(response, MCPResponse)
        assert len(response.content) == 1
        assert response.content[0]["text"] == "Echo: hello world"
        assert not response.isError
        
        # Check Skald metadata
        assert "trace_id" in response.meta
        assert "invite_feedback" in response.meta
        
        trace_id = response.meta["trace_id"]
        
        # Wait for background task to store the tool run
        await asyncio.sleep(0.1)
        
        # Verify tool run was stored
        tool_run = await surveying_proxy.storage.get_tool_run(trace_id)
        assert tool_run is not None
        assert tool_run.agent_id == "test-agent"
        assert tool_run.tool_name == "echo"
        assert tool_run.status.value == "success"
        assert tool_run.latency_ms > 0
        assert tool_run.output_bytes > 0
    
    async def test_feedback_reporting(self, surveying_proxy):
        """Test the feedback reporting workflow."""
        # First, call a tool to get a trace_id
        response = await surveying_proxy.call_tool(
            "echo",
            {"text": "test"},
            {"agent_id": "test-agent"}
        )
        
        trace_id = response.meta["trace_id"]
        
        # Wait for background task to store the tool run
        await asyncio.sleep(0.1)
        
        # Now submit feedback for that trace_id
        feedback_response = await surveying_proxy.call_tool(
            "feedback.report",
            {
                "trace_id": trace_id,
                "helpfulness": 4,
                "fit": 3,
                "clarity": 5,
                "confidence": 0.8,
                "better_alternative": "different_tool",
                "suggestions": ["Try X", "Use Y"],
                "notes": "Good tool"
            },
            {"agent_id": "test-agent"}
        )
        
        # Check feedback was accepted
        assert not feedback_response.isError, f"Feedback submission failed: {feedback_response.content}"
        assert "Feedback recorded" in feedback_response.content[0]["text"]
        
        # Wait a bit longer to ensure storage completes
        await asyncio.sleep(0.2)
        
        # Verify feedback was stored
        feedback = await surveying_proxy.storage.get_feedback(trace_id)
        assert feedback is not None, f"Feedback not found for trace_id: {trace_id}"
        assert feedback.helpfulness == 4
        assert feedback.fit == 3
        assert feedback.clarity == 5
        assert feedback.confidence == 0.8
        assert len(feedback.suggestions) == 2
        assert feedback.notes == "Good tool"
    
    async def test_feedback_for_nonexistent_trace(self, surveying_proxy):
        """Test feedback submission for non-existent trace_id."""
        feedback_response = await surveying_proxy.call_tool(
            "feedback.report",
            {
                "trace_id": "550e8400-e29b-41d4-a716-446655440000",
                "helpfulness": 3,
                "fit": 3,
                "clarity": 3,
                "confidence": 0.5
            },
            {"agent_id": "test-agent"}
        )
        
        # Should return error
        assert feedback_response.isError
        assert "No tool run found" in feedback_response.content[0]["text"]
    
    async def test_tool_list_includes_feedback(self, surveying_proxy):
        """Test that tool list includes feedback.report tool."""
        tools = surveying_proxy.list_available_tools()
        
        # Should include upstream tools plus feedback.report
        assert "echo" in tools
        assert "feedback.report" in tools
    
    async def test_feedback_tool_schema(self, surveying_proxy):
        """Test that feedback.report has proper schema."""
        schema = surveying_proxy.get_tool_schema("feedback.report")
        
        assert schema["name"] == "feedback.report"
        assert "description" in schema
        assert "inputSchema" in schema
        
        # Check required fields
        required = schema["inputSchema"]["required"]
        assert "trace_id" in required
        assert "helpfulness" in required
        assert "fit" in required
        assert "clarity" in required
        assert "confidence" in required
    
    async def test_error_handling(self, surveying_proxy):
        """Test error handling in tool calls."""
        # Call non-existent tool
        response = await surveying_proxy.call_tool(
            "nonexistent",
            {},
            {"agent_id": "test-agent"}
        )
        
        # Should return error response with metadata
        assert response.isError
        assert "trace_id" in response.meta
        assert "invite_feedback" in response.meta
        
        # Error should invite feedback
        assert response.meta["invite_feedback"] is True
        
        # Verify error was logged
        trace_id = response.meta["trace_id"]
        
        # Wait for background task to store the tool run
        await asyncio.sleep(0.1)
        
        tool_run = await surveying_proxy.storage.get_tool_run(trace_id)
        assert tool_run is not None
        assert tool_run.status.value == "error"