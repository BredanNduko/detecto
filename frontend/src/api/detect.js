import { apiFetch } from './client.js';

/**
 * POST /detect with a multipart upload.
 *
 * The Content-Type header is deliberately NOT set: the browser must generate it
 * so the multipart boundary matches the body.
 *
 * `confidenceThreshold` is an optional per-request floor (0.0–1.0). When set
 * the server discards detections below it *after* inference, so the shared
 * model is never mutated and two concurrent calls can filter at different
 * floors. Omit it to fall back to the server's CONFIDENCE_THRESHOLD setting.
 */
export function detectImage(file, { annotate = true, confidenceThreshold = null, signal } = {}) {
  const form = new FormData();
  form.append('file', file, file.name);
  form.append('annotate', String(annotate));
  if (confidenceThreshold != null) {
    form.append('confidence_threshold', String(confidenceThreshold));
  }
  return apiFetch('/detect', { method: 'POST', body: form, signal, timeoutMs: 120000 });
}

/** POST /detect for a demo image held under public/samples/. */
export async function detectSample(sampleName, { annotate = true, confidenceThreshold = null, signal } = {}) {
  const url = `${import.meta.env.BASE_URL || '/'}samples/${sampleName}`.replace('//', '/');
  const response = await fetch(url, { signal });
  if (!response.ok) {
    throw new Error(`Could not load the demo image ${sampleName} (status ${response.status}).`);
  }
  const blob = await response.blob();
  const file = new File([blob], sampleName, { type: blob.type || 'image/jpeg' });
  return detectImage(file, { annotate, confidenceThreshold });
}

export function getHealth() {
  return apiFetch('/health', { timeoutMs: 8000 });
}
