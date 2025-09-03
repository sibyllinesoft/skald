"""Standard I/O transport for Skald."""

from __future__ import annotations

import asyncio
import json
import sys
from typing import Any

import structlog

from skald.transport.base import Transport

logger = structlog.get_logger(__name__)


class StdioTransport(Transport):
    """Standard I/O transport for MCP communication."""

    def __init__(self, proxy) -> None:
        super().__init__(proxy)
        self._running = False
        self._task: asyncio.Task[None] | None = None

    async def serve(self, **kwargs: Any) -> None:
        """Start serving over stdio."""
        logger.info("Starting stdio transport")
        self._running = True

        try:
            await self.proxy.initialize()

            # Start the main message loop
            self._task = asyncio.create_task(self._message_loop())
            await self._task

        except asyncio.CancelledError:
            logger.info("Stdio transport cancelled")
        except Exception as e:
            logger.error("Stdio transport error", error=str(e))
            raise
        finally:
            await self.proxy.close()

    async def stop(self) -> None:
        """Stop the stdio transport."""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("Stdio transport stopped")

    async def _message_loop(self) -> None:
        """Main message processing loop."""
        while self._running:
            try:
                # Read from stdin
                line = await self._read_line()
                if not line:
                    break

                # Parse JSON-RPC message
                try:
                    message = json.loads(line)
                except json.JSONDecodeError as e:
                    logger.error("Invalid JSON received", error=str(e), line=line)
                    continue

                # Process message
                response = await self._process_message(message)

                # Send response if needed
                if response:
                    await self._write_response(response)

            except Exception as e:
                logger.error("Error in message loop", error=str(e))
                break

    async def _read_line(self) -> str | None:
        """Read a line from stdin."""
        loop = asyncio.get_event_loop()

        try:
            # Read from stdin in a thread to avoid blocking
            line = await loop.run_in_executor(None, sys.stdin.readline)
            return line.strip() if line else None
        except Exception as e:
            logger.error("Failed to read from stdin", error=str(e))
            return None

    async def _write_response(self, response: dict[str, Any]) -> None:
        """Write response to stdout."""
        try:
            json_response = json.dumps(response)
            sys.stdout.write(json_response + "\n")
            sys.stdout.flush()
        except Exception as e:
            logger.error("Failed to write response", error=str(e))

