
import type { DashboardMetrics } from "../types/metrics";

export async function fetchMetrics(
  adminKey: string,
  days: number
): Promise<DashboardMetrics> {
  const response = await fetch(`/api/admin/metrics?days=${days}`, {
    headers: {
      "X-Tomato-Admin-Key": adminKey,
    },
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail || `Request failed: ${response.status}`);
  }

  return response.json();
}
