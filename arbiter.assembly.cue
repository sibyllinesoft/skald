// Skald Event Streaming Extension - Arbiter Assembly Configuration
// MCP feedback adapter extension with event streaming and analytics

import "github.com/arbiter-framework/schemas/artifact"
import "github.com/arbiter-framework/schemas/profiles"

// Project artifact definition
Artifact: artifact.#Artifact & {
  kind: "service"
  language: "python"
  name: "skald-event-streaming"
  version: "2.0.0"
  description: "Extension of Skald MCP feedback adapter to include event streaming, analytics, and REST collector"
  
  build: {
    tool: "uv" // Python package manager
    targets: ["./src", "./tests"]
    matrix: {
      versions: ["3.11", "3.12"]
      os: ["linux", "darwin"] 
      arch: ["amd64", "arm64"]
    }
  }
  
  packaging: {
    publish: true
    registry: "pypi"
    artifact: "wheel"
  }

  // Runtime dependencies
  dependencies: {
    runtime: {
      "fastapi": ">=0.104.0"
      "sqlalchemy": ">=2.0.0" 
      "asyncio": "builtin"
      "pydantic": ">=2.0.0"
      "pyarrow": ">=14.0.0" // For Parquet export
    }
    development: {
      "pytest": ">=7.0.0"
      "pytest-asyncio": ">=0.21.0"
    }
  }
}

// Service-specific configuration  
Profile: profiles.#service & {
  semver: "strict"
  
  // API specification
  api: {
    version: "v2"
    base_path: "/v2"
    openapi: {
      version: "3.1.0"
      info: {
        title: "Skald Event Streaming API"
        description: "Event collection and analytics for MCP feedback system"
      }
    }
  }

  // Service contracts and SLOs
  contracts: {
    forbidBreaking: true
    slo: {
      availability: "99.5%"
      p95_response_time_ms: 100
      error_rate: 0.01
    }
    
    invariants: [
      // Event deduplication must work
      "all events must have unique (tenant_id, event_id) pairs",
      
      // Schema versioning must be backward compatible
      "schema_version field required for all events",
      
      // Critical events must never be dropped
      "events with error=true or invite_feedback=true must never be dropped",
      
      // Batch processing must handle errors gracefully
      "partial batch failures must return detailed error information",
      
      // Storage must be durable
      "SQLite WAL mode must be enabled for durability",
      
      // Parquet export must be consistent
      "daily Parquet exports must match SQLite data exactly"
    ]
  }

  // Quality gates
  quality: {
    test_coverage: 90
    complexity_max: 10
    documentation_coverage: 85
  }

  // Deployment configuration
  deployment: {
    type: "sidecar"
    ports: [4001]
    health_check: "/v2/health"
    
    storage: {
      sqlite: {
        path: "./data/events.db"
        mode: "WAL"
        backup_schedule: "daily"
      }
      parquet: {
        path: "./data/parquet/"
        partition_strategy: "daily_tenant"
      }
    }
  }
}
