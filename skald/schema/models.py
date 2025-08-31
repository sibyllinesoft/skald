"""Pydantic models for Skald feedback system."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, field_validator


class ToolStatus(str, Enum):
    """Status of a tool execution."""
    SUCCESS = "success"
    ERROR = "error"
    TIMEOUT = "timeout"


class BetterAlternative(str, Enum):
    """Better alternative suggestion for feedback."""
    DIFFERENT_TOOL = "different_tool"
    DIFFERENT_PARAMETERS = "different_parameters"
    SEQUENCE_OF_TOOLS = "sequence_of_tools"
    MANUAL_INTERVENTION = "manual_intervention"
    NO_ALTERNATIVE = ""


class FeedbackReport(BaseModel):
    """Structured feedback report for a tool execution.
    
    This matches the JSON schema defined in the arbiter specification.
    """
    
    trace_id: str = Field(..., description="UUID trace ID of the tool execution")
    helpfulness: int = Field(..., ge=1, le=5, description="How helpful was the tool (1-5)")
    fit: int = Field(..., ge=1, le=5, description="How well did the tool fit the task (1-5)")
    clarity: int = Field(..., ge=1, le=5, description="How clear was the tool output (1-5)")
    confidence: float = Field(
        ..., 
        ge=0.0, 
        le=1.0, 
        description="Confidence in this feedback (0.0-1.0)"
    )
    better_alternative: BetterAlternative = Field(
        default=BetterAlternative.NO_ALTERNATIVE,
        description="Suggestion for a better alternative approach"
    )
    suggestions: List[str] = Field(
        default_factory=list,
        max_length=3,
        description="Up to 3 short suggestions for improvement"
    )
    notes: str = Field(default="", description="Optional additional notes")
    
    @field_validator("suggestions")
    @classmethod
    def validate_suggestions(cls, v: List[str]) -> List[str]:
        """Validate suggestions are not too long and limit to 3."""
        if len(v) > 3:
            raise ValueError("Maximum 3 suggestions allowed")
        
        for suggestion in v:
            if len(suggestion) > 100:
                raise ValueError("Each suggestion must be ≤100 characters")
        
        return v
    
    @field_validator("trace_id")
    @classmethod
    def validate_trace_id(cls, v: str) -> str:
        """Validate trace_id is a valid UUID."""
        try:
            uuid.UUID(v)
        except ValueError:
            raise ValueError("trace_id must be a valid UUID")
        return v


class ToolRunMetadata(BaseModel):
    """Metadata for a tool execution run."""
    
    trace_id: str = Field(..., description="UUID trace ID")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), description="Execution timestamp")
    agent_id: str = Field(..., description="ID of the agent making the call")
    tool_name: str = Field(..., description="Name of the tool being executed")
    status: ToolStatus = Field(..., description="Execution status")
    latency_ms: float = Field(..., ge=0, description="Execution latency in milliseconds")
    output_bytes: int = Field(..., ge=0, description="Size of output in bytes")
    invite_feedback: bool = Field(..., description="Whether feedback is invited")
    opt_out: bool = Field(default=False, description="Whether collection was opted out")
    args_redacted: Dict[str, Any] = Field(
        default_factory=dict, 
        description="Redacted tool arguments"
    )
    
    @field_validator("trace_id")
    @classmethod
    def validate_trace_id(cls, v: str) -> str:
        """Validate trace_id is a valid UUID."""
        try:
            uuid.UUID(v)
        except ValueError:
            raise ValueError("trace_id must be a valid UUID")
        return v


class InvitePolicy(BaseModel):
    """Configuration for when to invite feedback."""
    
    error: bool = Field(default=True, description="Invite on errors")
    timeout: bool = Field(default=True, description="Invite on timeouts")
    p95_ms: float = Field(default=5000.0, description="Latency threshold for invites (ms)")
    large_output_kb: float = Field(
        default=256.0, 
        description="Output size threshold for invites (KB)"
    )
    sample_neutral: float = Field(
        default=0.1, 
        ge=0.0, 
        le=1.0, 
        description="Sampling rate for neutral calls (0.0-1.0)"
    )


class MCPResponse(BaseModel):
    """MCP tool response with Skald metadata."""
    
    content: List[Dict[str, Any]] = Field(default_factory=list)
    isError: bool = Field(default=False)
    meta: Dict[str, Any] = Field(default_factory=dict)
    
    @classmethod
    def with_skald_meta(
        cls, 
        content: List[Dict[str, Any]], 
        trace_id: str, 
        invite_feedback: bool,
        is_error: bool = False,
        original_meta: Optional[Dict[str, Any]] = None
    ) -> MCPResponse:
        """Create response with Skald metadata merged in."""
        meta = original_meta.copy() if original_meta else {}
        meta.update({
            "trace_id": trace_id,
            "invite_feedback": invite_feedback
        })
        
        return cls(
            content=content,
            isError=is_error,
            meta=meta
        )