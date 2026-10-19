/**
 * Single HTTP entry point. Every request goes through apiFetch so that base-URL
 * resolution, timeouts and error shaping live in exactly one place.
 */

const BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '');

const DEFAULT_TIMEOUT_MS = 60000;

export class ApiError extends Error {
  constructor(message, { status = 0, code = null, kind = 'http' } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.kind = kind; // 'network' | 'timeout' | 'http'
  }
}

/** Turn a non-OK response into an ApiError with a useful message. */
async function toApiError(response) {
  let detail = `Request failed with status ${response.status}.`;
  let code = null;
  try {
    const body = await response.json();
    if (body && typeof body.detail === 'string') detail = body.detail;
    else if (Array.isArray(body?.detail)) detail = body.detail.map((d) => d.msg).join('; ');
    code = body?.code ?? null;
  } catch {
    // Non-JSON error body (e.g. a proxy error page). Keep the status message.
  }
  return new ApiError(detail, { status: response.status, code });
}

export async function apiFetch(path, options = {}) {
  const { timeoutMs = DEFAULT_TIMEOUT_MS, ...init } = options;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(`${BASE_URL}${path}`, { ...init, signal: controller.signal });
    if (!response.ok) throw await toApiError(response);
    if (response.status === 204) return null;
    return await response.json();
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error.name === 'AbortError') {
      throw new ApiError(
        `No response within ${Math.round(timeoutMs / 1000)}s. The server may still be processing a large image.`,
        { kind: 'timeout' },
      );
    }
    throw new ApiError(
      `Cannot reach the Detecto API at ${BASE_URL}. Is the backend running? (${error.message})`,
      { kind: 'network', code: 'network_error' },
    );
  } finally {
    clearTimeout(timer);
  }
}

export { BASE_URL };
