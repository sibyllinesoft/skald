"""Tests for Skald schema models."""

import pytest
from pydantic import ValidationError

from skald.schema.models import BetterAlternative, FeedbackReport, ToolRunMetadata, ToolStatus


class TestFeedbackReport:
    """Test FeedbackReport model."""
    
    def test_valid_feedback_report(self) -> None:
        """Test creating a valid feedback report."""
        feedback = FeedbackReport(
            trace_id="550e8400-e29b-41d4-a716-446655440000",
            helpfulness=4,
            fit=3,
            clarity=5,
            confidence=0.8,
            better_alternative=BetterAlternative.DIFFERENT_TOOL,
            suggestions=["Try tool X", "Use parameter Y"],
            notes="This worked well overall"
        )
        
        assert feedback.trace_id == "550e8400-e29b-41d4-a716-446655440000"
        assert feedback.helpfulness == 4
        assert feedback.fit == 3
        assert feedback.clarity == 5
        assert feedback.confidence == 0.8
        assert feedback.better_alternative == BetterAlternative.DIFFERENT_TOOL
        assert len(feedback.suggestions) == 2
        assert feedback.notes == "This worked well overall"
    
    def test_minimal_feedback_report(self) -> None:
        """Test creating feedback report with only required fields."""
        feedback = FeedbackReport(
            trace_id="550e8400-e29b-41d4-a716-446655440000",
            helpfulness=3,
            fit=3,
            clarity=3,
            confidence=0.5
        )
        
        assert feedback.better_alternative == BetterAlternative.NO_ALTERNATIVE
        assert feedback.suggestions == []
        assert feedback.notes == ""
    
    def test_invalid_helpfulness(self) -> None:
        """Test validation of helpfulness field."""
        with pytest.raises(ValidationError):
            FeedbackReport(
                trace_id="550e8400-e29b-41d4-a716-446655440000",
                helpfulness=0,  # Too low
                fit=3,
                clarity=3,
                confidence=0.5
            )
        
        with pytest.raises(ValidationError):
            FeedbackReport(
                trace_id="550e8400-e29b-41d4-a716-446655440000", 
                helpfulness=6,  # Too high
                fit=3,
                clarity=3,
                confidence=0.5
            )
    
    def test_invalid_confidence(self) -> None:
        """Test validation of confidence field."""
        with pytest.raises(ValidationError):
            FeedbackReport(
                trace_id="550e8400-e29b-41d4-a716-446655440000",
                helpfulness=3,
                fit=3,
                clarity=3,
                confidence=-0.1  # Too low
            )
        
        with pytest.raises(ValidationError):
            FeedbackReport(
                trace_id="550e8400-e29b-41d4-a716-446655440000",
                helpfulness=3,
                fit=3,
                clarity=3,
                confidence=1.1  # Too high
            )
    
    def test_invalid_trace_id(self) -> None:
        """Test validation of trace_id field."""
        with pytest.raises(ValidationError):
            FeedbackReport(
                trace_id="not-a-uuid",
                helpfulness=3,
                fit=3,
                clarity=3,
                confidence=0.5
            )
    
    def test_too_many_suggestions(self) -> None:
        """Test validation of suggestions count."""
        with pytest.raises(ValidationError):
            FeedbackReport(
                trace_id="550e8400-e29b-41d4-a716-446655440000",
                helpfulness=3,
                fit=3,
                clarity=3,
                confidence=0.5,
                suggestions=["One", "Two", "Three", "Four"]  # Too many
            )
    
    def test_suggestion_too_long(self) -> None:
        """Test validation of suggestion length."""
        with pytest.raises(ValidationError):
            FeedbackReport(
                trace_id="550e8400-e29b-41d4-a716-446655440000",
                helpfulness=3,
                fit=3,
                clarity=3,
                confidence=0.5,
                suggestions=["x" * 101]  # Too long
            )


class TestToolRunMetadata:
    """Test ToolRunMetadata model."""
    
    def test_valid_tool_run(self) -> None:
        """Test creating valid tool run metadata."""
        metadata = ToolRunMetadata(
            trace_id="550e8400-e29b-41d4-a716-446655440000",
            agent_id="test-agent",
            tool_name="echo",
            status=ToolStatus.SUCCESS,
            latency_ms=150.5,
            output_bytes=1024,
            invite_feedback=True,
            opt_out=False,
            args_redacted={"text": "hello"}
        )
        
        assert metadata.trace_id == "550e8400-e29b-41d4-a716-446655440000"
        assert metadata.agent_id == "test-agent"
        assert metadata.tool_name == "echo"
        assert metadata.status == ToolStatus.SUCCESS
        assert metadata.latency_ms == 150.5
        assert metadata.output_bytes == 1024
        assert metadata.invite_feedback is True
        assert metadata.opt_out is False
        assert metadata.args_redacted == {"text": "hello"}
    
    def test_invalid_latency(self) -> None:
        """Test validation of negative latency."""
        with pytest.raises(ValidationError):
            ToolRunMetadata(
                trace_id="550e8400-e29b-41d4-a716-446655440000",
                agent_id="test-agent",
                tool_name="echo",
                status=ToolStatus.SUCCESS,
                latency_ms=-1.0,  # Negative
                output_bytes=1024,
                invite_feedback=True
            )
    
    def test_invalid_output_bytes(self) -> None:
        """Test validation of negative output bytes.""" 
        with pytest.raises(ValidationError):
            ToolRunMetadata(
                trace_id="550e8400-e29b-41d4-a716-446655440000",
                agent_id="test-agent",
                tool_name="echo",
                status=ToolStatus.SUCCESS,
                latency_ms=150.0,
                output_bytes=-1,  # Negative
                invite_feedback=True
            )