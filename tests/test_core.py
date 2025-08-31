"""Tests for Skald core functionality."""

import pytest
import tempfile
import os
import uuid
import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, Mock

from skald.core import SurveyingProxy
from skald.schema.models import FeedbackReport, ToolStatus, BetterAlternative
from skald.decorators import opt_out, suppressed, clear_opt_outs


class MockUpstreamServer:
    """Mock upstream MCP server."""
    
    def __init__(self):
        self.call_tool = AsyncMock()
        self.tools = {"test_tool": {"description": "Test tool"}}
    
    def list_tools(self):
        return list(self.tools.keys())
    
    def get_tool_schema(self, tool_name: str):
        return self.tools.get(tool_name, {})


class MockResponse:
    """Mock MCP response."""
    
    def __init__(self, content, is_error=False, meta=None):
        self.content = content
        self.isError = is_error
        self.meta = meta or {}


@pytest.fixture
async def proxy():
    """Create a SurveyingProxy for testing."""
    from skald.storage.base import StorageBackend
    from unittest.mock import AsyncMock, MagicMock
    import asyncio
    
    # Create a mock storage backend that behaves more realistically
    mock_storage = MagicMock(spec=StorageBackend)
    mock_storage.initialize = AsyncMock()
    mock_storage.close = AsyncMock()
    mock_storage.store_tool_run = AsyncMock()
    mock_storage.get_tool_run = AsyncMock(return_value=None)
    mock_storage.store_feedback = AsyncMock()
    mock_storage.get_feedback = AsyncMock(return_value=None)
    mock_storage.list_tool_runs = AsyncMock(return_value=[])
    mock_storage.cleanup_expired = AsyncMock(return_value=0)
    
    # Storage for retrieving data
    stored_tool_runs = {}
    stored_feedback = {}
    
    async def mock_store_tool_run(metadata):
        stored_tool_runs[metadata.trace_id] = metadata
    
    async def mock_get_tool_run(trace_id):
        return stored_tool_runs.get(trace_id)
    
    async def mock_store_feedback(feedback, agent_id):
        stored_feedback[feedback.trace_id] = feedback
    
    async def mock_get_feedback(trace_id):
        return stored_feedback.get(trace_id)
    
    mock_storage.store_tool_run.side_effect = mock_store_tool_run
    mock_storage.get_tool_run.side_effect = mock_get_tool_run
    mock_storage.store_feedback.side_effect = mock_store_feedback
    mock_storage.get_feedback.side_effect = mock_get_feedback
    
    upstream = MockUpstreamServer()
    proxy = SurveyingProxy(
        upstream=upstream,
        store=mock_storage,
        sample_neutral=0.0  # Don't invite feedback on success by default
    )
    
    await proxy.initialize()
    
    yield proxy
    
    await proxy.close()


class TestSurveyingProxyCore:
    """Test core SurveyingProxy functionality."""
    
    def setup_method(self):
        """Clear opt-outs before each test."""
        clear_opt_outs()
    
    async def test_successful_tool_call(self, proxy):
        """Test successful tool call adds metadata."""
        import asyncio
        
        # Mock upstream response
        proxy.upstream.call_tool.return_value = MockResponse([{"type": "text", "text": "success"}])
        
        response = await proxy.call_tool("test_tool", {"arg": "value"}, {"agent_id": "test-agent"})
        
        # Wait for background storage task
        await asyncio.sleep(0.1)
        
        # Check response has Skald metadata
        assert "trace_id" in response.meta
        assert "invite_feedback" in response.meta
        assert response.meta["invite_feedback"] is False  # Success with no sampling
        
        # Verify upstream was called
        proxy.upstream.call_tool.assert_called_once_with("test_tool", {"arg": "value"})
        
        # Check tool run was stored
        tool_run = await proxy.storage.get_tool_run(response.meta["trace_id"])
        assert tool_run is not None
        assert tool_run.agent_id == "test-agent"
        assert tool_run.tool_name == "test_tool"
        assert tool_run.status == ToolStatus.SUCCESS
    
    async def test_error_tool_call(self, proxy):
        """Test error tool call invites feedback."""
        import asyncio
        
        # Mock upstream to raise error
        proxy.upstream.call_tool.side_effect = ValueError("Tool failed")
        
        response = await proxy.call_tool("test_tool", {"arg": "value"}, {"agent_id": "test-agent"})
        
        # Wait for background storage task
        await asyncio.sleep(0.1)
        
        # Should be error response with feedback invitation
        assert response.isError
        assert response.meta["invite_feedback"] is True
        
        # Check error was stored
        tool_run = await proxy.storage.get_tool_run(response.meta["trace_id"])
        assert tool_run is not None
        assert tool_run.status == ToolStatus.ERROR
        assert tool_run.invite_feedback is True
    
    async def test_opt_out_decorator(self, proxy):
        """Test opt_out decorator prevents data collection."""
        @opt_out(reason="sensitive")
        def make_call():
            return asyncio.create_task(proxy.call_tool(
                "test_tool", 
                {"arg": "value"}, 
                {"agent_id": "test-agent"}
            ))
        
        import asyncio
        proxy.upstream.call_tool.return_value = MockResponse([{"type": "text", "text": "success"}])
        
        # Call within opted out function
        task = make_call()
        response = await task
        
        # Should still have metadata but no feedback invitation
        assert "trace_id" in response.meta
        assert response.meta["invite_feedback"] is False
        
        # Tool run should not be stored (opted out)
        tool_run = await proxy.storage.get_tool_run(response.meta["trace_id"])
        assert tool_run is None
    
    async def test_suppressed_context(self, proxy):
        """Test suppressed context prevents data collection."""
        proxy.upstream.call_tool.return_value = MockResponse([{"type": "text", "text": "success"}])
        
        with suppressed(reason="testing"):
            response = await proxy.call_tool("test_tool", {"arg": "value"}, {"agent_id": "test-agent"})
        
        # Should still have metadata but no feedback invitation
        assert "trace_id" in response.meta
        assert response.meta["invite_feedback"] is False
        
        # Tool run should not be stored (suppressed)
        tool_run = await proxy.storage.get_tool_run(response.meta["trace_id"])
        assert tool_run is None
    
    async def test_feedback_report_tool(self, proxy):
        """Test feedback.report tool functionality."""
        # First make a regular tool call to get a trace_id
        proxy.upstream.call_tool.return_value = MockResponse([{"type": "text", "text": "success"}])
        response = await proxy.call_tool("test_tool", {"arg": "value"}, {"agent_id": "test-agent"})
        trace_id = response.meta["trace_id"]
        
        # Wait for background task to store the tool run
        await asyncio.sleep(0.1)
        
        # Now submit feedback
        feedback_response = await proxy.call_tool(
            "feedback.report",
            {
                "trace_id": trace_id,
                "helpfulness": 4,
                "fit": 3,
                "clarity": 5,
                "confidence": 0.8
            },
            {"agent_id": "test-agent"}
        )
        
        assert not feedback_response.isError
        assert "Feedback recorded" in feedback_response.content[0]["text"]
        
        # Verify feedback was stored
        feedback = await proxy.storage.get_feedback(trace_id)
        assert feedback is not None
        assert feedback.helpfulness == 4
        assert feedback.fit == 3
        assert feedback.clarity == 5
        assert feedback.confidence == 0.8
    
    async def test_feedback_validation(self, proxy):
        """Test feedback validation rejects invalid data."""
        # Try to submit feedback with invalid helpfulness score
        feedback_response = await proxy.call_tool(
            "feedback.report",
            {
                "trace_id": str(uuid.uuid4()),
                "helpfulness": 0,  # Invalid - below minimum
                "fit": 3,
                "clarity": 5,
                "confidence": 0.8
            },
            {"agent_id": "test-agent"}
        )
        
        assert feedback_response.isError
        assert "Failed to record feedback" in feedback_response.content[0]["text"]
    
    async def test_invite_policy_latency(self, proxy):
        """Test invite policy triggers on high latency."""
        # Configure low latency threshold
        proxy.invite_policy.p95_ms = 10.0  # Very low threshold
        
        # Mock a slow response
        async def slow_response(*args, **kwargs):
            await asyncio.sleep(0.02)  # 20ms - above threshold
            return MockResponse([{"type": "text", "text": "slow"}])
        
        import asyncio
        proxy.upstream.call_tool.side_effect = slow_response
        
        response = await proxy.call_tool("test_tool", {"arg": "value"}, {"agent_id": "test-agent"})
        
        # Should invite feedback due to latency
        assert response.meta["invite_feedback"] is True
        
        # Wait for background task to store the tool run
        await asyncio.sleep(0.1)
        
        tool_run = await proxy.storage.get_tool_run(response.meta["trace_id"])
        assert tool_run.invite_feedback is True
    
    async def test_tool_list_includes_feedback(self, proxy):
        """Test that available tools includes feedback.report."""
        tools = proxy.list_available_tools()
        assert "test_tool" in tools  # From upstream
        assert "feedback.report" in tools  # Added by Skald
    
    async def test_feedback_tool_schema(self, proxy):
        """Test feedback.report tool has proper schema."""
        schema = proxy.get_tool_schema("feedback.report")
        
        assert schema["name"] == "feedback.report"
        assert "inputSchema" in schema
        
        # Check required fields are present
        required = schema["inputSchema"]["required"]
        expected_required = {"trace_id", "helpfulness", "fit", "clarity", "confidence"}
        assert set(required) == expected_required
        
        # Check field types and constraints
        properties = schema["inputSchema"]["properties"]
        assert properties["helpfulness"]["minimum"] == 1
        assert properties["helpfulness"]["maximum"] == 5
        assert properties["confidence"]["minimum"] == 0.0
        assert properties["confidence"]["maximum"] == 1.0
    
    async def test_custom_redactor(self, proxy):
        """Test custom data redaction."""
        def custom_redactor(args):
            redacted = args.copy()
            if "secret" in redacted:
                redacted["secret"] = "[CUSTOM_REDACTED]"
            return redacted
        
        # Update proxy redactor
        proxy.redactor = custom_redactor
        
        proxy.upstream.call_tool.return_value = MockResponse([{"type": "text", "text": "success"}])
        
        response = await proxy.call_tool(
            "test_tool", 
            {"arg": "value", "secret": "password123"}, 
            {"agent_id": "test-agent"}
        )
        
        # Wait for background task to store the tool run
        await asyncio.sleep(0.1)
        
        # Check redacted args were stored
        tool_run = await proxy.storage.get_tool_run(response.meta["trace_id"])
        assert tool_run.args_redacted["secret"] == "[CUSTOM_REDACTED]"
        assert tool_run.args_redacted["arg"] == "value"  # Non-sensitive preserved