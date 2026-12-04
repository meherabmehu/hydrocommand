export type Role = "coordinator" | "field_crew" | "nrw_analyst" | "admin";

export interface AuthUser {
  id: number;
  username: string;
  full_name: string;
  role: Role;
  crew_id: string | null;
  is_demo: boolean;
}

export interface ContributingFactor {
  signal: string;
  value: string;
  direction: string;
  detail: string;
}

export interface ModuleSignals {
  temporal?: Record<string, any>;
  hydraulic?: Record<string, any>;
  nlp?: Record<string, any>;
  impact?: Record<string, any>;
}

export interface QueueItem {
  rank: number;
  dma_id: string;
  dma_name: string;
  zone: string;
  priority_score: number;
  priority_level: "urgent" | "high" | "medium" | "low";
  issue_likelihood: number;
  leak_likelihood?: number;
  confidence: number;
  confidence_level: "high" | "medium" | "low";
  likely_cause: string;
  cause_label: string;
  recommended_action: string;
  review_required: boolean;
  conflict_detected: boolean;
  conflict_summary: string | null;
  degraded_mode: boolean;
  degraded_reason: string | null;
  sensor_status: "live" | "stale" | "offline" | "missing";
  uncertainty_note: string;
  alternative_explanations: string[];
  contributing_factors: ContributingFactor[];
  evidence_summary_en: string;
  alert_bn: string;
  safety_boundary_note: string;
  missing_roles: string[];
  recommended_crew: {
    crew_id: string;
    crew_name: string;
    shift: string;
    availability: string;
    skills: string[];
    zone_match: boolean;
    fit_score: number;
  } | null;
  latest_metric_ts: string | null;
  latest_metric_ts_bdt?: string | null;
  data_source_mix: string;
  module_signals: ModuleSignals;
  policy_version: string;
}

export interface CaseItem {
  case_id: string;
  work_order_id: string | null;
  dma_id: string;
  status: string;
  cause_assessment: string | null;
  priority_score: number;
  assigned_crew_id: string | null;
  assigned_by: string | null;
  coordinator_approved: boolean;
  coordinator_note: string | null;
  evidence_snapshot: Record<string, any> | null;
  safety_boundary_ack: boolean;
  created_at: string;
  updated_at: string;
  findings: Array<{
    id: number;
    crew_id: string;
    submitted_by: string;
    outcome: string;
    verified_cause: string | null;
    estimated_loss_m3_day: number | null;
    pressure_bar_measured: number | null;
    notes: string;
    created_at: string;
  }>;
}

export interface CrewItem {
  crew_id: string;
  name: string;
  role_code: string;
  home_zone: string;
  shift: string;
  availability: string;
  max_active_cases: number;
  active_case_count: number;
  skills: string[];
}
