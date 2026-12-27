
export interface ProviderMetric {
  provider: string;
  requests: number;
  spend_inr: number;
}

export interface TeamMetric {
  team_id: string;
  team_name: string;
  requests: number;
  spend_inr: number;
}

export interface DashboardMetrics {
  period_days: number;
  total_requests: number;
  failed_requests: number;
  error_rate_percent: number;
  total_spend_inr: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  cache_hits: number;
  cache_hit_rate_percent: number;
  p50_latency_ms: number | null;
  p95_latency_ms: number | null;
  providers: ProviderMetric[];
  teams: TeamMetric[];
}
