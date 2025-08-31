"""Tests for Skald transport modules."""

import pytest
import asyncio
import json
from unittest.mock import Mock, AsyncMock, MagicMock, patch
from io import StringIO

from skald.transport.stdio import StdioTransport
from skald.transport.tcp import TCPTransport
from skald.schema.models import MCPResponse


class MockProxy:
    """Mock proxy for transport testing."""
    
    def __init__(self):
        self.initialize = AsyncMock()
        self.close = AsyncMock()
        self.list_available_tools = Mock(return_value=["echo", "test"])
        self.get_tool_schema = Mock(return_value={"description": "Test tool"})
        self.call_tool = AsyncMock(return_value=MCPResponse(
            content=[{"type": "text", "text": "response"}],
            isError=False,
            meta={"trace_id": "test-trace"}
        ))


class TestStdioTransport:
    """Test StdioTransport functionality."""
    
    @pytest.fixture
    def mock_proxy(self):
        return MockProxy()
    
    @pytest.fixture
    def stdio_transport(self, mock_proxy):
        return StdioTransport(mock_proxy)
    
    def test_init(self, stdio_transport, mock_proxy):
        """Test StdioTransport initialization."""
        assert stdio_transport.proxy == mock_proxy
        assert stdio_transport._running is False
        assert stdio_transport._task is None
    
    async def test_stop_without_task(self, stdio_transport):
        """Test stopping transport without running task."""
        await stdio_transport.stop()
        assert not stdio_transport._running
    
    async def test_stop_with_task(self, stdio_transport):
        """Test stopping transport with running task."""
        import asyncio
        
        # Create a real task that we can cancel
        async def dummy_task():
            try:
                await asyncio.sleep(10)  # Long running task
            except asyncio.CancelledError:
                raise  # Re-raise to simulate proper cancellation
        
        # Create and start the task
        task = asyncio.create_task(dummy_task())
        stdio_transport._task = task
        stdio_transport._running = True
        
        # Give the task a moment to start
        await asyncio.sleep(0.01)
        
        await stdio_transport.stop()
        
        assert not stdio_transport._running
        assert task.cancelled()
    
    @patch('sys.stdin')
    async def test_read_line_success(self, mock_stdin, stdio_transport):
        """Test successful line reading from stdin."""
        mock_stdin.readline.return_value = "test line\n"
        
        result = await stdio_transport._read_line()
        
        assert result == "test line"
    
    @patch('sys.stdin')
    async def test_read_line_empty(self, mock_stdin, stdio_transport):
        """Test reading empty line from stdin."""
        mock_stdin.readline.return_value = ""
        
        result = await stdio_transport._read_line()
        
        assert result is None
    
    @patch('sys.stdin')
    async def test_read_line_exception(self, mock_stdin, stdio_transport):
        """Test exception handling in line reading."""
        mock_stdin.readline.side_effect = Exception("Read error")
        
        result = await stdio_transport._read_line()
        
        assert result is None
    
    @patch('sys.stdout')
    async def test_write_response_success(self, mock_stdout, stdio_transport):
        """Test successful response writing."""
        response = {"jsonrpc": "2.0", "id": 1, "result": "success"}
        
        await stdio_transport._write_response(response)
        
        mock_stdout.write.assert_called_once()
        mock_stdout.flush.assert_called_once()
    
    @patch('sys.stdout')
    async def test_write_response_exception(self, mock_stdout, stdio_transport):
        """Test exception handling in response writing."""
        mock_stdout.write.side_effect = Exception("Write error")
        response = {"jsonrpc": "2.0", "id": 1, "result": "success"}
        
        # Should not raise exception
        await stdio_transport._write_response(response)
    
    async def test_process_message_tools_list(self, stdio_transport):
        """Test processing tools/list message."""
        message = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/list",
            "params": {}
        }
        
        response = await stdio_transport._process_message(message)
        
        assert response["jsonrpc"] == "2.0"
        assert response["id"] == 1
        assert "result" in response
        assert "tools" in response["result"]
        assert len(response["result"]["tools"]) == 2
    
    async def test_process_message_tools_call_success(self, stdio_transport):
        """Test successful tools/call message."""
        message = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "echo",
                "arguments": {"text": "hello"}
            }
        }
        
        response = await stdio_transport._process_message(message)
        
        assert response["jsonrpc"] == "2.0"
        assert response["id"] == 1
        assert "result" in response
        assert response["result"]["content"] == [{"type": "text", "text": "response"}]
        assert response["result"]["isError"] is False
    
    async def test_process_message_tools_call_missing_name(self, stdio_transport):
        """Test tools/call message with missing tool name."""
        message = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "arguments": {"text": "hello"}
            }
        }
        
        response = await stdio_transport._process_message(message)
        
        assert response["jsonrpc"] == "2.0"
        assert response["id"] == 1
        assert "error" in response
        assert response["error"]["code"] == -32602
        assert "Missing tool name" in response["error"]["message"]
    
    async def test_process_message_initialize(self, stdio_transport):
        """Test initialize message."""
        message = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {}
        }
        
        response = await stdio_transport._process_message(message)
        
        assert response["jsonrpc"] == "2.0"
        assert response["id"] == 1
        assert "result" in response
        assert response["result"]["protocolVersion"] == "2024-11-05"
        assert "capabilities" in response["result"]
        assert "serverInfo" in response["result"]
    
    async def test_process_message_initialized_notification(self, stdio_transport):
        """Test notifications/initialized message."""
        message = {
            "jsonrpc": "2.0",
            "method": "notifications/initialized",
            "params": {}
        }
        
        response = await stdio_transport._process_message(message)
        
        assert response is None
    
    async def test_process_message_unknown_method(self, stdio_transport):
        """Test unknown method message."""
        message = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "unknown/method",
            "params": {}
        }
        
        response = await stdio_transport._process_message(message)
        
        assert response["jsonrpc"] == "2.0"
        assert response["id"] == 1
        assert "error" in response
        assert response["error"]["code"] == -32601
        assert "Method not found" in response["error"]["message"]
    
    async def test_process_message_exception(self, stdio_transport):
        """Test exception handling in message processing."""
        # Mock proxy to raise exception
        stdio_transport.proxy.list_available_tools.side_effect = Exception("Test error")
        
        message = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/list",
            "params": {}
        }
        
        response = await stdio_transport._process_message(message)
        
        assert response["jsonrpc"] == "2.0"
        assert response["id"] == 1
        assert "error" in response
        assert response["error"]["code"] == -32603
        assert "Internal error" in response["error"]["message"]
    
    async def test_message_loop_invalid_json(self, stdio_transport, mock_proxy):
        """Test message loop with invalid JSON."""
        stdio_transport._running = True
        with patch.object(stdio_transport, '_read_line') as mock_read:
            with patch.object(stdio_transport, '_write_response') as mock_write:
                mock_read.side_effect = ["invalid json", None]  # None to break loop
                
                await stdio_transport._message_loop()
                
                # Should continue processing after invalid JSON
                assert mock_read.call_count == 2
    
    async def test_message_loop_empty_line(self, stdio_transport):
        """Test message loop with empty line breaks."""
        stdio_transport._running = True
        with patch.object(stdio_transport, '_read_line') as mock_read:
            mock_read.return_value = None  # Simulate EOF
            
            await stdio_transport._message_loop()
            
            mock_read.assert_called_once()
    
    async def test_message_loop_exception(self, stdio_transport):
        """Test message loop exception handling."""
        stdio_transport._running = True
        with patch.object(stdio_transport, '_read_line') as mock_read:
            mock_read.side_effect = Exception("Read error")
            
            await stdio_transport._message_loop()
            
            mock_read.assert_called_once()
    
    @patch.object(StdioTransport, '_message_loop')
    async def test_serve_success(self, mock_message_loop, stdio_transport, mock_proxy):
        """Test successful serve operation."""
        mock_message_loop.return_value = None
        
        await stdio_transport.serve()
        
        mock_proxy.initialize.assert_called_once()
        mock_message_loop.assert_called_once()
        mock_proxy.close.assert_called_once()
    
    @patch.object(StdioTransport, '_message_loop')
    async def test_serve_cancelled(self, mock_message_loop, stdio_transport, mock_proxy):
        """Test serve operation with cancellation."""
        mock_message_loop.side_effect = asyncio.CancelledError()
        
        await stdio_transport.serve()
        
        mock_proxy.initialize.assert_called_once()
        mock_proxy.close.assert_called_once()
    
    @patch.object(StdioTransport, '_message_loop')
    async def test_serve_exception(self, mock_message_loop, stdio_transport, mock_proxy):
        """Test serve operation with exception."""
        mock_message_loop.side_effect = Exception("Test error")
        
        with pytest.raises(Exception, match="Test error"):
            await stdio_transport.serve()
        
        mock_proxy.close.assert_called_once()


class TestTCPTransport:
    """Test TCPTransport functionality."""
    
    @pytest.fixture
    def mock_proxy(self):
        return MockProxy()
    
    @pytest.fixture
    def tcp_transport(self, mock_proxy):
        return TCPTransport(mock_proxy)
    
    def test_init(self, tcp_transport, mock_proxy):
        """Test TCPTransport initialization."""
        assert tcp_transport.proxy == mock_proxy
        assert tcp_transport._server is None
    
    async def test_stop_without_server(self, tcp_transport):
        """Test stopping transport without server."""
        await tcp_transport.stop()
        assert tcp_transport._server is None
    
    async def test_stop_with_server(self, tcp_transport):
        """Test stopping transport with running server."""
        # Mock a running server
        mock_server = AsyncMock()
        tcp_transport._server = mock_server
        
        await tcp_transport.stop()
        
        mock_server.close.assert_called_once()
        mock_server.wait_closed.assert_called_once()
        assert tcp_transport._server is None
    
    async def test_process_message_tools_list(self, tcp_transport):
        """Test processing tools/list message."""
        message = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/list",
            "params": {}
        }
        
        response = await tcp_transport._process_message(message)
        
        assert response["jsonrpc"] == "2.0"
        assert response["id"] == 1
        assert "result" in response
        assert "tools" in response["result"]
        assert len(response["result"]["tools"]) == 2
    
    async def test_process_message_tools_call_success(self, tcp_transport):
        """Test successful tools/call message."""
        message = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "echo",
                "arguments": {"text": "hello"},
                "agent_id": "test-client"
            }
        }
        
        response = await tcp_transport._process_message(message)
        
        assert response["jsonrpc"] == "2.0"
        assert response["id"] == 1
        assert "result" in response
        assert response["result"]["content"] == [{"type": "text", "text": "response"}]
        assert response["result"]["isError"] is False
    
    async def test_process_message_tools_call_missing_name(self, tcp_transport):
        """Test tools/call message with missing tool name."""
        message = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "arguments": {"text": "hello"}
            }
        }
        
        response = await tcp_transport._process_message(message)
        
        assert response["jsonrpc"] == "2.0"
        assert response["id"] == 1
        assert "error" in response
        assert response["error"]["code"] == -32602
        assert "Missing tool name" in response["error"]["message"]
    
    async def test_process_message_initialize(self, tcp_transport):
        """Test initialize message."""
        message = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {}
        }
        
        response = await tcp_transport._process_message(message)
        
        assert response["jsonrpc"] == "2.0"
        assert response["id"] == 1
        assert "result" in response
        assert response["result"]["protocolVersion"] == "2024-11-05"
        assert "capabilities" in response["result"]
        assert "serverInfo" in response["result"]
    
    async def test_process_message_initialized_notification(self, tcp_transport):
        """Test notifications/initialized message."""
        message = {
            "jsonrpc": "2.0",
            "method": "notifications/initialized",
            "params": {}
        }
        
        response = await tcp_transport._process_message(message)
        
        assert response is None
    
    async def test_process_message_unknown_method(self, tcp_transport):
        """Test unknown method message."""
        message = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "unknown/method",
            "params": {}
        }
        
        response = await tcp_transport._process_message(message)
        
        assert response["jsonrpc"] == "2.0"
        assert response["id"] == 1
        assert "error" in response
        assert response["error"]["code"] == -32601
        assert "Method not found" in response["error"]["message"]
    
    async def test_process_message_exception(self, tcp_transport):
        """Test exception handling in message processing."""
        # Mock proxy to raise exception
        tcp_transport.proxy.list_available_tools.side_effect = Exception("Test error")
        
        message = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/list",
            "params": {}
        }
        
        response = await tcp_transport._process_message(message)
        
        assert response["jsonrpc"] == "2.0"
        assert response["id"] == 1
        assert "error" in response
        assert response["error"]["code"] == -32603
        assert "Internal error" in response["error"]["message"]
    
    async def test_handle_client_success(self, tcp_transport):
        """Test successful client handling."""
        # Mock reader and writer
        mock_reader = AsyncMock()
        mock_writer = AsyncMock()
        mock_writer.get_extra_info.return_value = ("127.0.0.1", 12345)
        
        # Mock successful message exchange
        message = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
        mock_reader.readline.side_effect = [
            json.dumps(message).encode('utf-8') + b'\n',
            b''  # EOF
        ]
        
        with patch.object(tcp_transport, '_process_message') as mock_process:
            mock_process.return_value = {"jsonrpc": "2.0", "id": 1, "result": {}}
            
            await tcp_transport._handle_client(mock_reader, mock_writer)
            
            mock_process.assert_called_once()
            mock_writer.write.assert_called_once()
            mock_writer.drain.assert_called_once()
    
    async def test_handle_client_invalid_json(self, tcp_transport):
        """Test client handling with invalid JSON."""
        mock_reader = AsyncMock()
        mock_writer = AsyncMock()
        mock_writer.get_extra_info.return_value = ("127.0.0.1", 12345)
        
        mock_reader.readline.side_effect = [
            b'invalid json\n',
            b''  # EOF
        ]
        
        await tcp_transport._handle_client(mock_reader, mock_writer)
        
        # Should not write any response for invalid JSON
        mock_writer.write.assert_not_called()
    
    async def test_handle_client_empty_line(self, tcp_transport):
        """Test client handling with empty lines."""
        mock_reader = AsyncMock()
        mock_writer = AsyncMock()
        mock_writer.get_extra_info.return_value = ("127.0.0.1", 12345)
        
        mock_reader.readline.side_effect = [
            b'\n',  # Empty line
            b''     # EOF
        ]
        
        await tcp_transport._handle_client(mock_reader, mock_writer)
        
        # Should skip empty lines
        mock_writer.write.assert_not_called()
    
    async def test_handle_client_cancelled(self, tcp_transport):
        """Test client handling with cancellation."""
        mock_reader = AsyncMock()
        mock_writer = AsyncMock()
        mock_writer.get_extra_info.return_value = ("127.0.0.1", 12345)
        mock_reader.readline.side_effect = asyncio.CancelledError()
        
        await tcp_transport._handle_client(mock_reader, mock_writer)
        
        mock_writer.close.assert_called_once()
        mock_writer.wait_closed.assert_called_once()
    
    async def test_handle_client_exception(self, tcp_transport):
        """Test client handling with exception."""
        mock_reader = AsyncMock()
        mock_writer = AsyncMock()
        mock_writer.get_extra_info.return_value = ("127.0.0.1", 12345)
        mock_reader.readline.side_effect = Exception("Read error")
        
        await tcp_transport._handle_client(mock_reader, mock_writer)
        
        mock_writer.close.assert_called_once()
        mock_writer.wait_closed.assert_called_once()
    
    @patch('asyncio.start_server')
    async def test_serve_success(self, mock_start_server, tcp_transport, mock_proxy):
        """Test successful serve operation."""
        mock_server = AsyncMock()
        mock_start_server.return_value = mock_server
        
        # Mock serve_forever to not run indefinitely
        async def mock_serve_forever():
            pass
        
        mock_server.serve_forever = mock_serve_forever
        mock_server.__aenter__ = AsyncMock(return_value=mock_server)
        mock_server.__aexit__ = AsyncMock(return_value=None)
        
        await tcp_transport.serve(host="localhost", port=8765)
        
        mock_proxy.initialize.assert_called_once()
        mock_start_server.assert_called_once_with(
            tcp_transport._handle_client,
            "localhost",
            8765
        )
        mock_proxy.close.assert_called_once()
    
    @patch('asyncio.start_server')
    async def test_serve_cancelled(self, mock_start_server, tcp_transport, mock_proxy):
        """Test serve operation with cancellation."""
        mock_server = AsyncMock()
        mock_start_server.return_value = mock_server
        
        # Mock cancellation during serve
        mock_server.__aenter__ = AsyncMock(return_value=mock_server)
        mock_server.__aexit__ = AsyncMock(return_value=None)
        mock_server.serve_forever.side_effect = asyncio.CancelledError()
        
        await tcp_transport.serve()
        
        mock_proxy.initialize.assert_called_once()
        mock_proxy.close.assert_called_once()
    
    @patch('asyncio.start_server')
    async def test_serve_exception(self, mock_start_server, tcp_transport, mock_proxy):
        """Test serve operation with exception."""
        mock_start_server.side_effect = Exception("Server error")
        
        with pytest.raises(Exception, match="Server error"):
            await tcp_transport.serve()
        
        mock_proxy.initialize.assert_called_once()
        mock_proxy.close.assert_called_once()