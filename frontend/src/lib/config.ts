/**
 * Public runtime configuration exposed to the browser.
 * Only variables prefixed with NEXT_PUBLIC_ are available in client bundles.
 */
const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";

function normalizeBaseUrl(url: string): string {
  return url.trim().replace(/\/+$/, "");
}

export const config = {
  apiBaseUrl: normalizeBaseUrl(
    process.env.NEXT_PUBLIC_API_URL || DEFAULT_API_BASE_URL,
  ),
} as const;
