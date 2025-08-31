#!/usr/bin/env python3
"""Demo script showing Skald MCP feedback collection in action."""

import asyncio
import json
import tempfile
from pathlib import Path

from skald import SurveyingProxy
from skald.schema.models import FeedbackReport


class DemoMCPServer:
    """Simple demo MCP server with a few tools."""
    
    def __init__(self):
        self.tools = {
            "calculator.add": {
                "description": "Add two numbers",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "a": {"type": "number", "description": "First number"},
                        "b": {"type": "number", "description": "Second number"}
                    },
                    "required": ["a", "b"]
                }
            },
            "text.reverse": {
                "description": "Reverse a text string",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string", "description": "Text to reverse"}
                    },
                    "required": ["text"]
                }
            },
            "slow_tool": {
                "description": "A tool that takes a long time (for testing latency thresholds)",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "delay": {"type": "number", "description": "Delay in seconds", "default": 6}
                    }
                }
            }
        }
    
    def list_tools(self):
        return list(self.tools.keys())
    
    def get_tool_schema(self, tool_name: str):
        return self.tools.get(tool_name, {})
    
    async def call_tool(self, name: str, arguments: dict):
        if name == "calculator.add":
            a = arguments.get("a", 0)
            b = arguments.get("b", 0)
            result = a + b
            return DemoResponse([{
                "type": "text", 
                "text": f"{a} + {b} = {result}"
            }])
        
        elif name == "text.reverse":
            text = arguments.get("text", "")
            reversed_text = text[::-1]
            return DemoResponse([{
                "type": "text",
                "text": f"Reversed: {reversed_text}"
            }])
        
        elif name == "slow_tool":
            delay = arguments.get("delay", 6)
            await asyncio.sleep(delay)
            return DemoResponse([{
                "type": "text",
                "text": f"Completed after {delay} seconds"
            }])
        
        else:
            raise ValueError(f"Unknown tool: {name}")


class DemoResponse:
    """Demo response object."""
    
    def __init__(self, content, is_error=False):
        self.content = content
        self.isError = is_error
        self.meta = {}


async def demonstrate_skald():
    """Run the Skald demonstration."""
    print("🎭 Skald MCP Feedback Adapter Demo")
    print("=" * 50)
    
    # Create temporary database
    temp_dir = tempfile.mkdtemp()
    db_path = Path(temp_dir) / "demo.db"
    store = f"sqlite:///{db_path}"
    
    print(f"📁 Using database: {db_path}")
    
    # Create demo upstream server
    upstream = DemoMCPServer()
    print(f"🔧 Created demo MCP server with tools: {upstream.list_tools()}")
    
    # Create surveying proxy with aggressive invitation settings for demo
    proxy = SurveyingProxy(
        upstream=upstream,
        store=store,
        invite_policy={
            "error": True,
            "timeout": True,
            "p95_ms": 1000.0,  # Low threshold to trigger on slow_tool
            "large_output_kb": 0.1  # Very low to trigger on most responses
        },
        sample_neutral=1.0,  # Always invite feedback for demo
        ttl_hours=24
    )
    
    await proxy.initialize()
    print("🚀 Surveying proxy initialized")
    
    try:
        # Demo 1: Normal tool call
        print("\n1️⃣ Normal tool call (calculator.add)")
        response1 = await proxy.call_tool(
            "calculator.add",
            {"a": 15, "b": 27},
            {"agent_id": "demo-agent"}
        )
        
        print(f"   Response: {response1.content[0]['text']}")
        print(f"   Trace ID: {response1.meta['trace_id']}")
        print(f"   Invite feedback: {response1.meta['invite_feedback']}")
        
        # Demo 2: Tool that triggers latency threshold
        print("\n2️⃣ Slow tool call (triggers latency invitation)")
        print("   (This will take 2 seconds...)")
        response2 = await proxy.call_tool(
            "slow_tool",
            {"delay": 2},
            {"agent_id": "demo-agent"}
        )
        
        print(f"   Response: {response2.content[0]['text']}")
        print(f"   Trace ID: {response2.meta['trace_id']}")
        print(f"   Invite feedback: {response2.meta['invite_feedback']} (due to latency)")
        
        # Demo 3: Tool call that errors
        print("\n3️⃣ Error tool call (triggers error invitation)")
        response3 = await proxy.call_tool(
            "nonexistent_tool",
            {},
            {"agent_id": "demo-agent"}
        )
        
        print(f"   Response: {response3.content[0]['text']}")
        print(f"   Trace ID: {response3.meta['trace_id']}")
        print(f"   Invite feedback: {response3.meta['invite_feedback']} (due to error)")
        
        # Demo 4: Submit feedback
        print("\n4️⃣ Submitting feedback for the first tool call")
        feedback_response = await proxy.call_tool(
            "feedback.report",
            {
                "trace_id": response1.meta['trace_id'],
                "helpfulness": 5,
                "fit": 4,
                "clarity": 5,
                "confidence": 0.9,
                "better_alternative": "",
                "suggestions": ["Could include more decimal places", "Maybe show the calculation steps"],
                "notes": "Simple and effective calculator tool"
            },
            {"agent_id": "demo-agent"}
        )
        
        print(f"   Feedback response: {feedback_response.content[0]['text']}")
        
        # Demo 5: Query stored data
        print("\n5️⃣ Querying stored data")
        
        # List tool runs
        tool_runs = await proxy.storage.list_tool_runs(limit=10)
        print(f"   Found {len(tool_runs)} tool runs:")
        
        for run in tool_runs:
            print(f"     • {run.tool_name} ({run.status.value}) - {run.latency_ms:.1f}ms")
            
            # Check if feedback exists
            feedback = await proxy.storage.get_feedback(run.trace_id)
            if feedback:
                print(f"       └─ Feedback: {feedback.helpfulness}/5 helpfulness, {feedback.confidence:.1f} confidence")
        
        # Demo 6: Tool list includes feedback.report
        print("\n6️⃣ Available tools (including feedback.report)")
        all_tools = proxy.list_available_tools()
        for tool in all_tools:
            print(f"   • {tool}")
        
        print("\n✅ Demo completed successfully!")
        print(f"📊 Database contains feedback data at: {db_path}")
        
    finally:
        await proxy.close()


if __name__ == "__main__":
    print("Running Skald demo...")
    asyncio.run(demonstrate_skald())
    print("Demo finished!")