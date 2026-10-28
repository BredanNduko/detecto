import { useCallback, useEffect, useRef, useState } from 'react';
import { detectSample } from '../api/detect.js';

/**
 * Runs a detection and tracks its lifecycle.
 *
 * The `busy` guard is the important part: while a request is in flight a second
 * call is ignored, so rapid clicks or double-drops can never queue up duplicate
 * inferences on the server.
 *
 * `run` forwards an optional options object to the API runner thunk, so callers
 * can pass a per-request confidence threshold without the hook knowing about
 * the multipart form.
 */
export function useDetection() {
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [sourceLabel, setSourceLabel] = useState(null);
  const inFlight = useRef(false);

  useEffect(() => () => {
    inFlight.current = false;
  }, []);

  const run = useCallback(async (runner, label, options) => {
    if (inFlight.current) return null;
    inFlight.current = true;
    setBusy(true);
    setError(null);
    try {
      const data = await runner(options);
      setResult(data);
      setSourceLabel(label ?? null);
      return data;
    } catch (caught) {
      // Never swallow the failure: surface it, and clear the stale result so
      // the UI cannot show boxes from an older image next to a new error.
      setError(caught);
      setResult(null);
      return null;
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }, []);

  const runSample = useCallback(
    (fileName, options) => run(() => detectSample(fileName, options), fileName, options),
    [run],
  );

  const reset = useCallback(() => {
    setResult(null);
    setError(null);
    setSourceLabel(null);
  }, []);

  return { result, error, busy, sourceLabel, run, runSample, reset, setError };
}

export default useDetection;
