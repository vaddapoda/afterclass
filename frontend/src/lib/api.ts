import { config } from "@/lib/config";

export type HealthState = "ok" | "degraded" | "unavailable";

export interface DependencyStatus {
  status: HealthState;
  detail?: string | null;
}

export interface HealthResponse {
  status: HealthState;
  service: string;
  version: string;
  environment: string;
  timestamp: string;
  checks: Record<string, DependencyStatus>;
}

/**
 * Fetches the versioned FastAPI health endpoint.
 * Throws if the backend is unreachable or responds with a non-OK status.
 */
export async function fetchBackendHealth(
  signal?: AbortSignal,
): Promise<HealthResponse> {
  const response = await fetch(`${config.apiBaseUrl}/api/v1/health`, {
    method: "GET",
    headers: { Accept: "application/json" },
    cache: "no-store",
    signal,
  });

  if (!response.ok) {
    throw new Error(`Backend responded with HTTP ${response.status}`);
  }

  return (await response.json()) as HealthResponse;
}
