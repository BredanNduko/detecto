import { ApiError } from '../api/client.js';

/**
 * Renders an error with a hint that matches its cause, so the user is never
 * left with a generic "something went wrong".
 */
export default function ErrorMessage({ error, onDismiss, onRetry }) {
  if (!error) return null;

  const message = typeof error === 'string' ? error : error.message || 'Unexpected error.';
  const kind = typeof error === 'string' ? 'generic' : error.kind;
  const status = typeof error === 'string' ? null : error.status;

  let hint = null;
  if (kind === 'network') {
    hint = 'Start the backend with: cd backend && uvicorn app.main:app --reload';
  } else if (kind === 'timeout') {
    hint = 'The image may be very large. Try a smaller image or raise INFERENCE_MAX_DIMENSION carefully.';
  } else if (status === 413) {
    hint = 'Increase MAX_UPLOAD_BYTES / MAX_IMAGE_DIMENSION in backend/.env, or use a smaller image.';
  } else if (status === 415) {
    hint = 'Only JPEG and PNG are supported. Convert the file and try again.';
  } else if (status === 400) {
    hint = 'The file could not be decoded as an image. It may be corrupted or misnamed.';
  } else if (status === 503) {
    hint = 'The detection model is not loaded. Check the backend startup logs and MODEL_PATH.';
  } else if (status === 401) {
    hint = 'The reset token does not match RESET_TOKEN in backend/.env.';
  }

  return (
    <div className={`alert alert--error${error instanceof ApiError ? '' : ''}`} role="alert">
      <div className="alert__body">
        <strong>{message}</strong>
        {hint ? <p className="alert__hint">{hint}</p> : null}
      </div>
      <div className="alert__actions">
        {onRetry ? (
          <button type="button" className="btn btn--ghost" onClick={onRetry}>
            Retry
          </button>
        ) : null}
        {onDismiss ? (
          <button type="button" className="btn btn--ghost" onClick={onDismiss} aria-label="Dismiss error">
            Dismiss
          </button>
        ) : null}
      </div>
    </div>
  );
}
