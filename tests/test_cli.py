"""Tests for Skald CLI functionality."""

import pytest
from unittest.mock import MagicMock, AsyncMock, patch
import sys
from click.testing import CliRunner


class TestDummyMCPServer:
    """Test DummyMCPServer functionality."""
    
    def test_list_tools(self):
        """Test that list_tools returns expected tools."""
        from skald.cli import DummyMCPServer
        
        server = DummyMCPServer()
        tools = server.list_tools()
        
        assert "echo" in tools
        assert "math.add" in tools
        assert len(tools) == 2
    
    def test_get_tool_schema(self):
        """Test get_tool_schema returns correct schemas."""
        from skald.cli import DummyMCPServer
        
        server = DummyMCPServer()
        
        # Test echo tool schema
        echo_schema = server.get_tool_schema("echo")
        assert echo_schema["description"] == "Echo back the input text"
        assert "inputSchema" in echo_schema
        assert echo_schema["inputSchema"]["required"] == ["text"]
        
        # Test math.add tool schema  
        math_schema = server.get_tool_schema("math.add")
        assert math_schema["description"] == "Add two numbers"
        assert "inputSchema" in math_schema
        assert set(math_schema["inputSchema"]["required"]) == {"a", "b"}
        
        # Test unknown tool
        unknown_schema = server.get_tool_schema("unknown")
        assert unknown_schema == {}
    
    @pytest.mark.asyncio
    async def test_call_tool_echo(self):
        """Test calling the echo tool."""
        from skald.cli import DummyMCPServer, MockMCPResponse
        
        server = DummyMCPServer()
        
        response = await server.call_tool("echo", {"text": "Hello World"})
        
        assert isinstance(response, MockMCPResponse)
        assert not response.isError
        assert response.content == [{"type": "text", "text": "Echo: Hello World"}]
    
    @pytest.mark.asyncio
    async def test_call_tool_math_add(self):
        """Test calling the math.add tool."""
        from skald.cli import DummyMCPServer, MockMCPResponse
        
        server = DummyMCPServer()
        
        response = await server.call_tool("math.add", {"a": 5, "b": 3})
        
        assert isinstance(response, MockMCPResponse)
        assert not response.isError
        assert response.content == [{"type": "text", "text": "5 + 3 = 8"}]
    
    @pytest.mark.asyncio
    async def test_call_tool_unknown(self):
        """Test calling an unknown tool raises exception."""
        from skald.cli import DummyMCPServer
        
        server = DummyMCPServer()
        
        with pytest.raises(ValueError, match="Unknown tool: unknown"):
            await server.call_tool("unknown", {})
    
    @pytest.mark.asyncio
    async def test_call_tool_invalid_args(self):
        """Test calling tool with invalid/missing arguments."""
        from skald.cli import DummyMCPServer, MockMCPResponse
        
        server = DummyMCPServer()
        
        # Missing required argument - but the implementation handles this gracefully
        response = await server.call_tool("echo", {})
        
        assert isinstance(response, MockMCPResponse)
        assert not response.isError
        assert response.content == [{"type": "text", "text": "Echo: "}]  # Empty text


class TestCLIMain:
    """Test CLI main functionality."""
    
    def test_main_help(self):
        """Test that main command shows help."""
        from skald.cli import main
        
        runner = CliRunner()
        result = runner.invoke(main, ['--help'])
        
        assert result.exit_code == 0
        assert "Skald MCP feedback adapter" in result.output
    
    @patch('skald.cli.asyncio.run')
    def test_main_stdio_subcommand(self, mock_asyncio_run):
        """Test main with stdio subcommand."""
        from skald.cli import main
        
        runner = CliRunner()
        result = runner.invoke(main, ['stdio'])
        
        # Should have called asyncio.run
        assert mock_asyncio_run.called
        assert result.exit_code == 0
    
    @patch('skald.cli.asyncio.run')
    def test_main_tcp_subcommand(self, mock_asyncio_run):
        """Test main with tcp subcommand."""
        from skald.cli import main
        
        runner = CliRunner()
        result = runner.invoke(main, ['tcp'])
        
        # Should have called asyncio.run
        assert mock_asyncio_run.called
        assert result.exit_code == 0
    
    def test_main_no_subcommand(self):
        """Test main with no subcommand shows help."""
        from skald.cli import main
        
        runner = CliRunner()
        result = runner.invoke(main, [])
        
        assert result.exit_code == 0
        assert "Usage:" in result.output


class TestMockMCPResponse:
    """Test MockMCPResponse functionality."""
    
    def test_mock_response_creation(self):
        """Test MockMCPResponse creation."""
        from skald.cli import MockMCPResponse
        
        response = MockMCPResponse([{"type": "text", "text": "test"}])
        
        assert response.content == [{"type": "text", "text": "test"}]
        assert not response.isError
        assert response.meta == {}
    
    def test_mock_response_with_error(self):
        """Test MockMCPResponse with error flag."""
        from skald.cli import MockMCPResponse
        
        response = MockMCPResponse([{"type": "text", "text": "error"}], is_error=True)
        
        assert response.content == [{"type": "text", "text": "error"}]
        assert response.isError
        assert response.meta == {}