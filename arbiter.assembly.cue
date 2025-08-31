// Arbiter Assembly Configuration
// Skald - MCP Feedback Adapter Library

import "github.com/arbiter-framework/schemas/artifact"
import "github.com/arbiter-framework/schemas/profiles"

// Project artifact definition
Artifact: artifact.#Artifact & {
  kind: "library"
  language: "python"
  name: "skald"
  description: "In-process adapter library for Python MCP servers that enables structured feedback collection on tool usefulness, clarity, and fit"
  
  build: {
    tool: "uv" // Python build tool
    targets: ["./skald"]
    matrix: {
      versions: ["3.9", "3.10", "3.11", "3.12"]
      os: ["linux", "darwin", "windows"] 
      arch: ["amd64", "arm64"]
    }
  }
  
  packaging: {
    publish: true
    registry: "pypi"
    artifact: "wheel"
  }
  
  features: {
    // Core features based on TODO.md
    transparent_wrapping: {
      description: "Intercepts MCP tool calls and adds trace_id with metrics"
      components: ["SurveyingProxy", "tool_wrapping", "metrics_collection"]
    }
    feedback_reporting: {
      description: "Structured feedback collection via feedback.report tool"  
      components: ["feedback_tool", "json_schema_validation", "rating_system"]
    }
    opt_out_controls: {
      description: "Decorator and context manager for suppressing feedback collection"
      components: ["decorator", "context_manager", "per_tool_config"]  
    }
    invite_logic: {
      description: "Smart feedback invitation based on errors, latency, and sampling"
      components: ["invite_policy", "threshold_detection", "sampling"]
    }
    storage_system: {
      description: "SQLite default with optional Parquet export and redaction"
      components: ["sqlite_store", "parquet_export", "data_redaction"]
    }
    transport_support: {
      description: "Support for stdio, TCP, and Unix socket transports"  
      components: ["stdio_transport", "tcp_transport", "unix_transport"]
    }
  }
}

// Profile-specific configuration
Profile: profiles.#library & {
  semver: "strict"
  apiSurface: {
    source: "manual" 
    file: "./skald/__init__.py"
    exports: [
      "SurveyingProxy",
      "opt_out", 
      "suppressed"
    ]
  }
  contracts: {
    forbidBreaking: true
    invariants: [
      "SurveyingProxy must maintain upstream MCP server interface compatibility",
      "All tool calls must generate valid trace_id metadata", 
      "Feedback schema validation must be strict and enforced",
      "Opt-out mechanisms must completely suppress data collection",
      "Storage operations must be transactional and consistent"
    ]
  }
  
  // Schema definitions for structured feedback
  schemas: {
    feedback_report: {
      trace_id: "string"
      helpfulness: "1-5" 
      fit: "1-5"
      clarity: "1-5"
      confidence: "0.0-1.0"
      better_alternative: "enum | ''"
      suggestions: ["string", "string", "string"] // max 3, ≤100 chars each
      notes: "string"
    }
    
    tool_run_metadata: {
      trace_id: "uuid"
      invite_feedback: "boolean"
      timestamp: "datetime"
      agent_id: "string" 
      tool_name: "string"
      status: "enum[success|error|timeout]"
      latency_ms: "number"
      output_bytes: "number"
      opt_out: "boolean"
      args_redacted: "json"
    }
  }
}
