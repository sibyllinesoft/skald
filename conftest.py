"""Pytest configuration for Skald tests."""

import pytest
import asyncio
import sys
from unittest.mock import MagicMock, AsyncMock

# Setup mocks before any imports
if 'structlog' not in sys.modules:
    class MockLogger:
        def info(self, *args, **kwargs):
            pass
        def warning(self, *args, **kwargs):
            pass
        def error(self, *args, **kwargs):
            pass
        def debug(self, *args, **kwargs):
            pass

    structlog_mock = MagicMock()
    structlog_mock.get_logger.return_value = MockLogger()
    sys.modules['structlog'] = structlog_mock

# Create specific mocks for async operations
class MockAsyncCursor:
    def __init__(self, result=None):
        self.result = result
    
    async def fetchone(self):
        return self.result
    
    async def fetchall(self):
        return [self.result] if self.result else []
    
    async def close(self):
        pass

class MockAsyncConnection:
    def __init__(self):
        self._data = {}  # Store for mock database
        self._feedback = {}  # Store for mock feedback
    
    async def execute(self, query, params=None):
        # Mock database operations based on query type
        if "INSERT INTO tool_runs" in query and params:
            # Store data for retrieval
            trace_id = params[0]
            self._data[trace_id] = params
            cursor = MockAsyncCursor()
        elif "INSERT INTO feedback_reports" in query and params:
            # Store feedback data
            trace_id = params[0]
            self._feedback[trace_id] = params
            cursor = MockAsyncCursor()
        elif "SELECT" in query and "FROM tool_runs" in query and params:
            # Retrieve stored tool run data
            trace_id = params[0]
            if trace_id in self._data:
                stored_data = self._data[trace_id]
                cursor = MockAsyncCursor(stored_data)
            else:
                cursor = MockAsyncCursor(None)
        elif "SELECT" in query and "FROM feedback_reports" in query and params:
            # Retrieve stored feedback data
            trace_id = params[0]
            if trace_id in self._feedback:
                stored_data = self._feedback[trace_id]
                cursor = MockAsyncCursor(stored_data)
            else:
                cursor = MockAsyncCursor(None)
        else:
            # Default case - return empty cursor
            cursor = MockAsyncCursor()
        return cursor
    
    async def commit(self):
        pass
    
    async def __aenter__(self):
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass
    
    async def close(self):
        pass

aiosqlite_mock = MagicMock()
aiosqlite_mock.connect = AsyncMock(return_value=MockAsyncConnection())

# Mock other dependencies
mock_modules = {
    'aiosqlite': aiosqlite_mock,
    'uvloop': MagicMock(),
    'pyarrow': MagicMock(),
    'fastparquet': MagicMock(),
    'asyncio_mqtt': MagicMock(),
}

for module_name, mock_module in mock_modules.items():
    if module_name not in sys.modules:
        sys.modules[module_name] = mock_module


@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()