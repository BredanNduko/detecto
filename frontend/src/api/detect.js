import { apiFetch } from './client.js';

/**
 * POST /detect with a multipart upload.
 *
 * The Content-Type header is deliberately NOT set: the browser must generate it
 * so the multipart boundary matches the body.
 */
export function detectImage(file, { annotate = true, signal } = {}) {
  const form = new FormData();
  form.append('file', file, file.name);
  form.append('annotate', String(annotate));
  return apiFetch('/detect', { method: 'POST', body: form, signal, timeoutMs: 120000 });
}

/** POST /detect for a demo image held under public/samples/. */
export async function detectSample(sampleName, { annotate = true, signal } = {}) {
  const url = `${import.meta.env.BASE_URL || '/'}samples/${sampleName}`.replace('//', '/');
  const response = await fetch(url, { signal });
  if (!response.ok) {
    throw new Error(`Could not load the demo image ${sampleName} (status ${response.status}).`);
  }
  const blob = await response.blob();
  const file = new File([blob], sampleName, { type: blob.type || 'image/jpeg' });
  return detectImage(file, { annotate });
}

export function getHealth() {
  return apiFetch('/health', { timeoutMs: 8000 });
}
