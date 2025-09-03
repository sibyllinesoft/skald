#!/usr/bin/env python3
"""Test that examples are executable and work correctly."""

import subprocess
import sys
from pathlib import Path


def test_demo():
    """Test that demo.py runs without errors."""
    demo_path = Path(__file__).parent / "demo.py"
    
    try:
        result = subprocess.run(
            [sys.executable, str(demo_path)],
            capture_output=True,
            text=True,
            timeout=30,  # 30 second timeout
        )
        
        if result.returncode != 0:
            print(f"❌ Demo failed with return code {result.returncode}")
            print(f"STDOUT: {result.stdout}")
            print(f"STDERR: {result.stderr}")
            return False
        
        # Check for expected output patterns
        output = result.stdout
        expected_patterns = [
            "🎭 Skald MCP Feedback Adapter Demo",
            "✅ Demo completed successfully!",
            "Demo finished!"
        ]
        
        for pattern in expected_patterns:
            if pattern not in output:
                print(f"❌ Expected pattern not found: {pattern}")
                return False
        
        print("✅ Demo runs successfully and produces expected output")
        return True
        
    except subprocess.TimeoutExpired:
        print("❌ Demo timed out after 30 seconds")
        return False
    except Exception as e:
        print(f"❌ Demo failed with exception: {e}")
        return False


if __name__ == "__main__":
    success = test_demo()
    sys.exit(0 if success else 1)