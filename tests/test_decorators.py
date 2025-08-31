"""Tests for Skald decorators and opt-out functionality."""

import pytest

from skald.decorators import clear_opt_outs, is_function_opted_out, is_opted_out, opt_out, suppressed


class TestOptOutDecorator:
    """Test opt_out decorator."""
    
    def setup_method(self) -> None:
        """Clear opt-outs before each test."""
        clear_opt_outs()
    
    def test_opt_out_decorator(self) -> None:
        """Test that opt_out decorator registers functions."""
        @opt_out(reason="test reason")
        def test_function() -> str:
            return "test"
        
        is_opted, reason = is_function_opted_out(test_function)
        assert is_opted
        assert reason == "test reason"
    
    def test_opt_out_context_during_call(self) -> None:
        """Test that opt_out context is set during decorated function call."""
        results = []
        
        @opt_out(reason="sensitive data")
        def opted_out_function() -> None:
            is_opted, reason = is_opted_out()
            results.append((is_opted, reason))
        
        # Before calling, should not be opted out
        assert not is_opted_out()[0]
        
        # During call, should be opted out
        opted_out_function()
        assert results[0] == (True, "sensitive data")
        
        # After call, should not be opted out
        assert not is_opted_out()[0]
    
    def test_function_not_opted_out(self) -> None:
        """Test function that is not opted out."""
        def normal_function() -> str:
            return "normal"
        
        is_opted, reason = is_function_opted_out(normal_function)
        assert not is_opted
        assert reason is None


class TestSuppressedContextManager:
    """Test suppressed context manager."""
    
    def test_suppressed_context(self) -> None:
        """Test suppressed context manager."""
        # Before context, should not be opted out
        assert not is_opted_out()[0]
        
        with suppressed(reason="benchmark"):
            # Inside context, should be opted out
            is_opted, reason = is_opted_out()
            assert is_opted
            assert reason == "benchmark"
        
        # After context, should not be opted out
        assert not is_opted_out()[0]
    
    def test_nested_suppressed_contexts(self) -> None:
        """Test nested suppressed contexts."""
        with suppressed(reason="outer"):
            is_opted, reason = is_opted_out()
            assert is_opted
            assert reason == "outer"
            
            with suppressed(reason="inner"):
                is_opted, reason = is_opted_out()
                assert is_opted
                assert reason == "inner"  # Inner overrides outer
            
            # Back to outer context
            is_opted, reason = is_opted_out()
            assert is_opted
            assert reason == "outer"
        
        # Outside all contexts
        assert not is_opted_out()[0]
    
    def test_suppressed_with_exception(self) -> None:
        """Test that suppressed context is cleaned up even with exceptions."""
        with pytest.raises(ValueError):
            with suppressed(reason="test"):
                raise ValueError("test error")
        
        # Should not be opted out after exception
        assert not is_opted_out()[0]


class TestCombinedOptOut:
    """Test combination of decorator and context manager."""
    
    def setup_method(self) -> None:
        """Clear opt-outs before each test."""
        clear_opt_outs()
    
    def test_decorator_inside_suppressed(self) -> None:
        """Test opted-out function called inside suppressed context."""
        @opt_out(reason="decorator")
        def opted_function() -> tuple[bool, str | None]:
            return is_opted_out()
        
        with suppressed(reason="context"):
            # Decorator should take precedence
            is_opted, reason = opted_function()
            assert is_opted
            assert reason == "decorator"
    
    def test_suppressed_without_decorator(self) -> None:
        """Test normal function called inside suppressed context."""
        def normal_function() -> tuple[bool, str | None]:
            return is_opted_out()
        
        with suppressed(reason="context"):
            is_opted, reason = normal_function()
            assert is_opted
            assert reason == "context"