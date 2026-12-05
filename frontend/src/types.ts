export type SeverityLevel = "CRITICAL" | "HIGH" | "MEDIUM" | "LOW" | "SAFE";
export type ReviewStatus = "OPEN" | "CONFIRMED" | "DISMISSED";

export interface AuthUser {
  username: string;
  role: "admin" | "reviewer" | "viewer";
  token: string;
}

export interface OverviewMetrics {
  kpis: {
    total_calls: number;
    calls_audited: number;
    calls_pending: number;
    failed_evaluations: number;
    total_violations: number;
    critical_violations: number;
    violation_rate_pct: number;
    avg_latency_ms: number;
    p95_latency_ms: number;
    p99_latency_ms: number;
    throughput_calls_per_sec: number;
    queue_depth: number;
  };
  severity_distribution: { severity: string; count: number }[];
  category_distribution: { category: string; count: number }[];
  status_breakdown: { status: string; count: number }[];
  calls_over_time: { time: string; total: number; violations: number; safe: number }[];
  recent_critical_violations: {
    violation_id: string;
    call_id: string;
    policy_id: string;
    category: string;
    severity: SeverityLevel;
    offending_statement: string;
    speaker: string;
    review_status: ReviewStatus;
    created_at: string | null;
  }[];
}

export interface AuditListItem {
  audit_id: string;
  call_id: string;
  agent_id: string;
  evaluation_status: string;
  overall_risk_level: SeverityLevel;
  risk_score: number;
  violation_count: number;
  severity_distribution: Record<string, number>;
  processing_duration_ms: number;
  evaluated_at: string | null;
  evaluation_method: string;
  llm_provider: string;
  llm_model: string | null;
  policy_version: string;
  summary: string;
  failure_reason: string | null;
  categories: string[];
}

export interface UtteranceItem {
  sequence_index: number;
  speaker: string;
  raw_speaker: string;
  text: string;
  timestamp: string | null;
  contains_sensitive_info: boolean;
  sensitive_tags: string[];
}

export interface ViolationItem {
  violation_id: string;
  call_id: string;
  policy_id: string;
  policy_version: string;
  category: string;
  severity: SeverityLevel;
  description: string;
  evidence: string;
  speaker: string;
  offending_statement: string;
  utterance_index: number | null;
  timestamp: string | null;
  confidence_score: number;
  detection_source: string;
  recommended_action: string;
  created_at?: string | null;
  review_status: ReviewStatus;
  review_notes: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
}

export interface CallDetail {
  call_id: string;
  audit_id: string;
  idempotency_key: string;
  agent_id: string;
  customer_id: string;
  call_timestamp: string | null;
  ingested_at: string | null;
  status: string;
  retry_count: number;
  last_error: string | null;
  metadata: Record<string, unknown>;
  utterances: UtteranceItem[];
  audit: {
    audit_id: string;
    evaluation_status: string;
    overall_risk_level: SeverityLevel;
    risk_score: number;
    violation_count: number;
    severity_distribution: Record<string, number>;
    processing_duration_ms: number;
    evaluated_at: string | null;
    evaluation_method: string;
    llm_provider: string;
    llm_model: string | null;
    policy_version: string;
    summary: string;
    evidence_metadata: Record<string, unknown>;
    failure_reason: string | null;
    is_locked: boolean;
    violations: ViolationItem[];
  } | null;
}

export interface PolicyItem {
  policy_id: string;
  name: string;
  category: string;
  severity: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
  is_active: boolean;
  is_deterministic_critical: boolean;
  speaker_target: "agent" | "customer" | "conversation" | "all";
  description: string;
  recommended_action: string;
  patterns: string[];
  negation_guards: string[];
  required_disclosure_patterns: string[];
  version: number;
  updated_at: string | null;
}

export interface PolicyVersionItem {
  version_tag: string;
  policy_id: string | null;
  change_summary: string;
  changed_by: string;
  policy_count: number;
  created_at: string | null;
}

export interface SystemHealth {
  queue: {
    backend: string;
    healthy: boolean;
    stream_name: string;
    consumer_group: string;
    queue_depth: number;
    pending_count: number;
    dlq_depth: number;
  };
  runtime: {
    uptime_seconds: number;
    calls_received_session: number;
    calls_audited_session: number;
    calls_failed_session: number;
    calls_quarantined_session: number;
    duplicates_prevented: number;
    retries_total: number;
    dlq_total: number;
    avg_latency_ms: number;
    p95_latency_ms: number;
    p99_latency_ms: number;
    throughput_calls_per_sec: number;
    workers: {
      worker_id: string;
      status: string;
      processed_count: number;
      failed_count: number;
      retry_count: number;
      current_call_id: string | null;
      last_heartbeat_age_s: number;
    }[];
  };
  failed_calls_total: number;
  dlq_jobs: {
    call_id: string;
    audit_id: string;
    retry_count: number;
    error_message: string;
    created_at: string | null;
  }[];
}

export interface SafeSettings {
  app_name: string;
  app_env: string;
  app_version: string;
  evaluation_mode: string;
  llm_provider: string;
  openai_model: string;
  openai_api_key_configured: boolean;
  llm_timeout_seconds: number;
  database_backend: string;
  queue_backend: string;
  queue_healthy: boolean;
  worker_concurrency: number;
  worker_batch_size: number;
  queue_max_retries: number;
  rate_limit_requests_per_minute: number;
  max_payload_bytes: number;
  max_utterances_per_call: number;
}
