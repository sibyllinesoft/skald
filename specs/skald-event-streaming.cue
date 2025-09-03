// Skald Event Streaming Extension Specification
// Based on TODO.md requirements for extending Skald MCP feedback adapter

product: {
	name: "Skald Event Streaming Extension"
	version: "2.0.0"
	description: "Extension of Skald MCP feedback adapter to include event streaming, analytics, and REST collector"
	
	// Core architecture principles
	architecture: {
		type: "sidecar_wrapper"
		coupling: "minimal" // fire-and-forget batching for minimal coupling
		storage: "sqlite_wal" // SQLite with WAL mode
		analytics: "parquet_export" // Daily Parquet files for analytics
	}
}

// REST API Specification
api: {
	version: "v2"
	base_url: "http://localhost:4001" // Local collector service
	
	endpoints: {
		// Primary event ingestion endpoint
		events: {
			path: "/v2/events"
			method: "POST"
			description: "Batch event ingestion endpoint"
			
			request: {
				content_types: ["application/json", "application/x-ndjson"]
				encodings: ["identity", "gzip"] // Accept gzip compression
				max_batch_size: 128 // KB limit per batch
				
				body_formats: {
					json_array: "Array of event objects"
					ndjson: "Newline-delimited JSON events"
				}
			}
			
			responses: {
				"200": {
					description: "Batch processed successfully"
					schema: {
						accepted: "number" // Count of accepted events
						rejected: "number" // Count of rejected events  
						errors: "[{idx: number, reason: string}]" // Per-event errors
					}
				}
				"413": {
					description: "Payload too large"
					headers: {
						maxBatchBytes: "number" // Hint for client batch splitting
					}
				}
				"429": {
					description: "Rate limited"
					headers: {
						"Retry-After": "number" // Seconds to wait
					}
				}
				"503": {
					description: "Service unavailable"
					headers: {
						"Retry-After": "number" // Seconds to wait
					}
				}
			}
		}
		
		// Health check endpoint
		health: {
			path: "/v2/health"
			method: "GET"
			description: "Service health status"
		}
		
		// Optional Parquet export trigger
		export: {
			path: "/v2/export/parquet"
			method: "POST"
			description: "Trigger Parquet export manually"
		}
		
		// Basic operational stats
		stats: {
			path: "/v2/stats"
			method: "GET"
			description: "Basic operational metrics"
		}
	}
	
	// Authentication & Authorization
	auth: {
		local_dev: "none" // No auth for local development
		production: "bearer_token" // Bearer token for production
		mtls: false // No mTLS requirement initially
	}
}

// Event Schema v2
events: {
	schema_version: 2
	
	// Core event fields
	core_fields: {
		event_id: {
			type: "string"
			format: "uuid_v7"
			description: "Unique event identifier for deduplication"
			required: true
		}
		
		trace_id: {
			type: "string" 
			description: "Links events in the same trace"
			required: true
		}
		
		span_id: {
			type: "string"
			description: "Current span identifier"
			required: true
		}
		
		parent_span_id: {
			type: "string"
			description: "Parent span identifier"
			required: false
		}
		
		event_type: {
			type: "string"
			enum: ["tool_run_started", "tool_run_finished", "tool_run_error", "feedback_submitted"]
			description: "Type of event being recorded"
			required: true
		}
		
		timestamp: {
			type: "string"
			format: "iso8601"
			description: "Event occurrence time"
			required: true
		}
	}
	
	// Context fields
	context_fields: {
		agent_session_id: {
			type: "string"
			description: "Agent session identifier"
			required: false
		}
		
		mcp_id: {
			type: "string"  
			description: "MCP server identifier"
			required: false
		}
		
		tool_name: {
			type: "string"
			description: "Name of the tool being invoked"
			required: true
		}
		
		tool_version: {
			type: "string"
			description: "Version of the tool"
			required: false
		}
		
		model_id: {
			type: "string"
			description: "AI model identifier if known"
			required: false
		}
		
		tenant_id: {
			type: "string"
			description: "Tenant identifier for multi-tenancy"
			required: true
		}
	}
	
	// Timing breakdown fields
	timing_fields: {
		t_request: {
			type: "string"
			format: "iso8601"
			description: "Request initiation time"
			required: true
		}
		
		t_upstream_start: {
			type: "string"
			format: "iso8601"  
			description: "Upstream call start time"
			required: false
		}
		
		t_upstream_end: {
			type: "string"
			format: "iso8601"
			description: "Upstream call end time"  
			required: false
		}
		
		t_response: {
			type: "string"
			format: "iso8601"
			description: "Response completion time"
			required: true
		}
		
		// Computed timing breakdowns
		queue_ms: {
			type: "number"
			description: "Time spent in queue (milliseconds)"
			required: false
		}
		
		network_ms: {
			type: "number"
			description: "Network latency (milliseconds)"
			required: false
		}
		
		server_ms: {
			type: "number"
			description: "Server processing time (milliseconds)"
			required: false
		}
		
		serialize_ms: {
			type: "number"
			description: "Serialization time (milliseconds)"
			required: false
		}
	}
	
	// Size metrics
	size_fields: {
		in_bytes: {
			type: "number"
			description: "Input payload size in bytes"
			required: false
		}
		
		out_bytes: {
			type: "number"
			description: "Output payload size in bytes"
			required: false
		}
	}
	
	// Error information
	error_fields: {
		error_class: {
			type: "string"
			description: "Error classification"
			required: false
		}
		
		error_code: {
			type: "string"
			description: "Specific error code"
			required: false
		}
	}
	
	// Privacy & security
	redaction_fields: {
		args_redacted: {
			type: "boolean"
			description: "Whether arguments were redacted for privacy"
			required: false
		}
		
		redaction_rule_id: {
			type: "string"
			description: "Identifier of redaction rule applied"
			required: false
		}
	}
}

// Emitter Component (SurveyingProxy Integration)
emitter: {
	component_name: "SkaldEmitter"
	integration_point: "SurveyingProxy.call_tool and feedback.report paths"
	
	// Configuration
	config: {
		endpoint: {
			type: "string"
			default: "http://localhost:4001/v2/events"
			description: "Collector endpoint URL"
		}
		
		batch_size: {
			type: "number"
			default: 64
			description: "Max events per batch"
		}
		
		flush_ms: {
			type: "number"
			default: 5000
			description: "Max time between flushes (milliseconds)"
		}
		
		max_batch_bytes: {
			type: "number"  
			default: 131072 // 128KB
			description: "Maximum batch size in bytes"
		}
		
		backoff: {
			initial_ms: 1000
			max_ms: 30000
			multiplier: 2.0
			description: "Exponential backoff configuration"
		}
	}
	
	// Behavior specifications
	behavior: {
		buffer_type: "ring_buffer"
		flush_triggers: ["batch_size_reached", "time_elapsed", "shutdown"]
		
		// Error handling
		on_413_response: "split_batch_and_retry"
		on_429_503_response: "exponential_backoff"
		
		// Drop policy under sustained failure
		drop_policy: {
			order: [1, 2, 3, 4] // Priority order
			1: "neutral_success_events" // Drop first
			2: "tool_run_started_events"  
			3: "tool_run_finished_events"
			4: "never_drop" // errors and invite_feedback=true events
		}
		
		// Fallback persistence
		fallback_queue: {
			type: "sqlite" // OR "append_only_log"
			drain_on_recovery: true
			description: "Durable local spill for failed sends"
		}
	}
}

// Storage & Analytics
storage: {
	// OLTP Storage (SQLite)
	oltp: {
		engine: "sqlite"
		mode: "WAL" // Write-Ahead Logging
		write_pattern: "single_writer_batched"
		
		indexes: [
			"(tenant_id, tool_name, t_request DESC)",
			"(trace_id)",
			"(event_id)" // For deduplication
		]
		
		ttl_cleanup: {
			enabled: true
			retention_days: 30 // Configurable
			cleanup_schedule: "daily"
		}
		
		deduplication: {
			key: "(tenant_id, event_id)"
			strategy: "ignore_duplicates"
		}
	}
	
	// OLAP Storage (Parquet)
	olap: {
		format: "parquet"
		partitioning: {
			scheme: "daily_tenant"
			path_pattern: "parquet/dt=YYYY-MM-DD/tenant_id={tenant_id}/*.parquet"
		}
		
		async_writer: {
			enabled: true
			schedule: "daily_rotation"
			compression: "snappy"
		}
		
		// Analytics compatibility
		compatibility: ["duckdb", "polars", "clickhouse", "trino"]
		cloud_ready: "s3_compatible" // Straight lift to S3 + analytics engines
	}
}

// Analytics Queries Unlocked
analytics: {
	fleet_performance: {
		query: "P95/P99 latency by tool/MCP over time"
		dimensions: ["tool_name", "mcp_id", "time_bucket"]
		metrics: ["p95_latency", "p99_latency", "throughput"]
	}
	
	error_analysis: {  
		query: "Error rate by MCP version"
		dimensions: ["mcp_id", "tool_version", "error_class"]
		metrics: ["error_rate", "error_count"]
	}
	
	feedback_funnel: {
		query: "Invite to submitted feedback conversion"
		pipeline: ["invite_feedback=true", "feedback_submitted", "tool_feedback.valid"]
		metrics: ["conversion_rate", "feedback_quality"]
	}
}

// Implementation Phases
implementation: {
	phases: [
		{
			phase: 1
			name: "Schema v2 & Adapters"
			tasks: [
				"Add IDs/timing fields to ToolRunMetadata family",
				"Implement schema_version=2",
				"Maintain v1 compatibility"
			]
		},
		{
			phase: 2 
			name: "Emitter Module"
			tasks: [
				"Implement SkaldEmitter with configuration",
				"Wire to SurveyingProxy.call_tool",
				"Wire to feedback.report paths",
				"Add ring buffer and batching logic"
			]
		},
		{
			phase: 3
			name: "Collector MVP" 
			tasks: [
				"Build asyncio REST service",
				"Implement /v2/events endpoint only",
				"Add Pydantic model validation",
				"Implement WAL SQLite writes",
				"Add basic metrics and /v2/health endpoint"
			]
		},
		{
			phase: 4
			name: "Parquet Export"
			tasks: [
				"Add background task for daily rotation",
				"Implement skald export parquet CLI command", 
				"Add SQLite to Parquet backfill capability"
			]
		}
	]
}

// Quality & Compliance
quality: {
	design_principles: [
		"Maintain current design philosophy",
		"No gateway required",
		"Minimal coupling through fire-and-forget",
		"Local dev story remains frictionless", 
		"Clear production scaling path"
	]
	
	compatibility: {
		backward: "v1 events continue to work"
		forward: "v2 schema extensible"
		deployment: "no breaking changes to existing Skald usage"
	}
	
	performance_targets: {
		latency_overhead: "<5ms per tool call"
		memory_overhead: "<10MB for emitter buffer"
		storage_efficiency: ">10:1 compression ratio with Parquet"
	}
}