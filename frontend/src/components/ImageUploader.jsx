import { useCallback, useEffect, useRef, useState } from 'react';
import { detectImage, detectSample } from '../api/detect.js';
import { formatBytes } from '../utils/formatters.js';

const MAX_BYTES = 8 * 1024 * 1024; // mirrors backend MAX_UPLOAD_BYTES
const ACCEPTED = ['image/jpeg', 'image/jpg', 'image/png'];

function sampleUrl(file) {
  return `${import.meta.env.BASE_URL || '/'}samples/${file}`.replace('//', '/');
}

/**
 * File selection + request dispatch.
 *
 * `onDetect(runner, label, previewUrl)` receives a thunk rather than a file, so
 * this component stays presentational: it never touches the API client and the
 * page keeps ownership of the request lifecycle (via useDetection). Local
 * validation happens first so the user gets an instant, specific message
 * instead of a round trip.
 */
export default function ImageUploader({ samples = [], onDetect, busy = false, onError, options = {} }) {
  const [preview, setPreview] = useState(null);
  const [file, setFile] = useState(null);
  const [dragging, setDragging] = useState(false);
  const [localError, setLocalError] = useState(null);

  // Release the object URL on change/unmount, otherwise each upload leaks a blob.
  useEffect(() => {
    return () => {
      if (preview?.revoke && preview.url) URL.revokeObjectURL(preview.url);
    };
  }, [preview]);

  const reject = useCallback(
    (message) => {
      setLocalError(message);
      onError?.(message);
    },
    [onError],
  );

  const acceptFile = useCallback(
    (candidate) => {
      setLocalError(null);
      if (!candidate) return;
      if (candidate.type && !ACCEPTED.includes(candidate.type)) {
        reject(`Unsupported file type "${candidate.type || 'unknown'}". Upload a JPEG or PNG.`);
        return;
      }
      if (candidate.size === 0) {
        reject('That file is empty.');
        return;
      }
      if (candidate.size > MAX_BYTES) {
        reject(
          `File is too large (${formatBytes(candidate.size)}). Maximum is ${formatBytes(MAX_BYTES)}.`,
        );
        return;
      }
      setFile(candidate);
      setPreview((old) => {
        if (old?.revoke && old.url) URL.revokeObjectURL(old.url);
        return { url: URL.createObjectURL(candidate), name: candidate.name, isSample: false, revoke: true };
      });
    },
    [reject],
  );

  const detectSelected = useCallback(() => {
    if (!file) {
      setLocalError('Choose an image first.');
      return;
    }
    setLocalError(null);
    onDetect?.(() => detectImage(file, options), file.name, preview?.url, options);
  }, [file, onDetect, preview, options]);

  const detectSampleImage = useCallback(
    (sample) => {
      setLocalError(null);
      setFile(null);
      setPreview((old) => {
        if (old?.revoke && old.url) URL.revokeObjectURL(old.url);
        return { url: sampleUrl(sample.file), name: sample.file, isSample: true, revoke: false };
      });
      // Demo frames are detected with annotate=false: the client-side canvas
      // overlay draws the boxes, which is what proves coordinate scaling works.
      onDetect?.(
        () => detectSample(sample.file, { annotate: false, ...options }),
        sample.file,
        sampleUrl(sample.file),
        options,
      );
    },
    [onDetect, options],
  );

  const clear = useCallback(() => {
    setFile(null);
    setLocalError(null);
    setPreview((old) => {
      if (old?.revoke && old.url) URL.revokeObjectURL(old.url);
      return null;
    });
  }, []);

  return (
    <section className="panel">
      <header className="panel__head">
        <h2>Image input</h2>
        <p className="panel__hint">JPEG or PNG, up to {formatBytes(MAX_BYTES)}.</p>
      </header>

      <div
        className={`dropzone${dragging ? ' dropzone--active' : ''}${busy ? ' dropzone--busy' : ''}`}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          acceptFile(event.dataTransfer.files?.[0]);
        }}
      >
        <input
          id="detecto-file"
          className="visually-hidden"
          type="file"
          accept="image/jpeg,image/png"
          onChange={(event) => acceptFile(event.target.files?.[0])}
          disabled={busy}
        />
        <label htmlFor="detecto-file" className="dropzone__label">
          <strong>Drop an image here</strong>
          <span>or click to browse your files</span>
        </label>
      </div>

      {preview ? (
        <figure className="preview">
          <img src={preview.url} alt={`Selected: ${preview.name}`} />
          <figcaption>
            {preview.isSample ? 'Demo image' : 'Selected file'}: <code>{preview.name}</code>
          </figcaption>
        </figure>
      ) : null}

      <div className="actions">
        <button type="button" className="btn btn--primary" onClick={detectSelected} disabled={!file || busy}>
          {busy ? 'Detecting…' : 'Detect people'}
        </button>
        <button type="button" className="btn" onClick={clear} disabled={busy}>
          Clear
        </button>
        {busy ? <span className="status status--busy">Processing…</span> : null}
      </div>

      {localError ? (
        <p className="inline-error" role="alert">
          {localError}
        </p>
      ) : null}

      {samples.length > 0 ? (
        <div className="samples">
          <h3>Demo images ({samples.length})</h3>
          <ul className="samples__grid">
            {samples.map((sample) => (
              <li key={sample.file}>
                <button
                  type="button"
                  className="sample"
                  onClick={() => detectSampleImage(sample)}
                  disabled={busy}
                  title={`${sample.description} — ground truth: ${sample.expectedPeople} person(s)`}
                >
                  <img src={sampleUrl(sample.file)} alt={sample.description} loading="lazy" />
                  <span>{sample.label}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}
