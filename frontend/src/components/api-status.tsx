"use client";

import { useCallback, useEffect, useState } from "react";
import { fetchBackendHealth, type HealthResponse } from "@/lib/api";
import { config } from "@/lib/config";

type StatusState =
  | { kind: "checking" }
  | { kind: "online"; data: HealthResponse }
  | { kind: "offline"; message: string };

export function ApiStatus() {
  const [state, setState] = useState<StatusState>({ kind: "checking" });
  const [refreshToken, setRefreshToken] = useState(0);

  const retry = useCallback(() => {
    setState({ kind: "checking" });
    setRefreshToken((token) => token + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();

    async function check() {
      try {
        const data = await fetchBackendHealth(controller.signal);
        if (!controller.signal.aborted) {
          setState({ kind: "online", data });
        }
      } catch (error) {
        if (controller.signal.aborted) {
          return;
        }
        const message =
          error instanceof Error ? error.message : "Unable to reach backend API";
        setState({ kind: "offline", message });
      }
    }

    void check();
    return () => controller.abort();
  }, [refreshToken]);

  return (
    <section
      aria-label="Backend API status"
      className="rounded-2xl border border-zinc-200 bg-white p-6 shadow-sm dark:border-zinc-800 dark:bg-zinc-900"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <span
            className={
              state.kind === "online"
                ? "h-2.5 w-2.5 rounded-full bg-emerald-500"
                : state.kind === "offline"
                  ? "h-2.5 w-2.5 rounded-full bg-amber-500"
                  : "h-2.5 w-2.5 animate-pulse rounded-full bg-zinc-400"
            }
            aria-hidden="true"
          />
          <h2 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
            Backend API
          </h2>
        </div>

        <button
          type="button"
          onClick={retry}
          className="rounded-lg border border-zinc-200 px-3 py-1.5 text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-800"
        >
          Check again
        </button>
      </div>

      <p className="mt-2 font-mono text-xs text-zinc-500 dark:text-zinc-400">
        {config.apiBaseUrl}/api/v1/health
      </p>

      <div className="mt-4 text-sm text-zinc-600 dark:text-zinc-300">
        {state.kind === "checking" && <p>Checking backend connectivity…</p>}

        {state.kind === "online" && (
          <dl className="grid grid-cols-2 gap-x-6 gap-y-2 sm:grid-cols-4">
            <div>
              <dt className="text-xs text-zinc-500 dark:text-zinc-400">Status</dt>
              <dd className="font-medium capitalize text-emerald-700 dark:text-emerald-400">
                {state.data.status}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-zinc-500 dark:text-zinc-400">Service</dt>
              <dd className="font-medium">{state.data.service}</dd>
            </div>
            <div>
              <dt className="text-xs text-zinc-500 dark:text-zinc-400">Version</dt>
              <dd className="font-mono text-xs leading-5">{state.data.version}</dd>
            </div>
            <div>
              <dt className="text-xs text-zinc-500 dark:text-zinc-400">
                Environment
              </dt>
              <dd className="font-medium capitalize">{state.data.environment}</dd>
            </div>
          </dl>
        )}

        {state.kind === "offline" && (
          <p className="text-amber-700 dark:text-amber-400">
            Not connected ({state.message}). The frontend runs independently —
            start the FastAPI server when you want to verify API connectivity.
          </p>
        )}
      </div>
    </section>
  );
}
