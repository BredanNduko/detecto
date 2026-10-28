import { useCallback, useMemo, useState } from 'react';
import DetectionCanvas from '../components/DetectionCanvas.jsx';
import DetectionTable from '../components/DetectionTable.jsx';
import ErrorMessage from '../components/ErrorMessage.jsx';
import ImageUploader from '../components/ImageUploader.jsx';
import Spinner from '../components/Spinner.jsx';
import { ConfidenceCard, CountCard, ProcessingTime } from '../components/CountCard.jsx';
import { useDetection } from '../hooks/useDetection.js';
import { SAMPLE_IMAGES } from '../utils/sampleImages.js';
import { formatMs, formatTimestamp } from '../utils/formatters.js';

const DEFAULT_THRESHOLD = 0.5;

export default function DetectionPage() {
  const { result, error, busy, sourceLabel, run, setError } = useDetection();
  const [previewUrl, setPreviewUrl] = useState(null);
  const [showBoxes, setShowBoxes] = useState(true);
  const [view, setView] = useState('overlay'); // 'overlay' | 'annotated'
  const [threshold, setThreshold] = useState(DEFAULT_THRESHOLD);
  const [thresholdEnabled, setThresholdEnabled] = useState(false);

  // The options object is recreated per render but its contents are what matter:
  // the runner thunk captures it at call time, so a slider change between
  // renders is harmless.
  const thresholdOptions = useMemo(
    () => (thresholdEnabled ? { confidenceThreshold: threshold } : {}),
    [thresholdEnabled, threshold],
  );

  // The page owns the image URL so the overlay canvas can be scaled against the
  // natural size of exactly the image that was sent.
  const handleDetect = useCallback(
    async (runner, label, url) => {
      setPreviewUrl(url ?? null);
      setView('overlay');
      await run(runner, label, thresholdOptions);
    },
    [run, thresholdOptions],
  );

  const thresholdPercent = Math.round(threshold * 100);
  const hasAnnotation = result?.annotated_image != null;
  const src = view === 'annotated' && hasAnnotation
    ? `data:image/jpeg;base64,${result.annotated_image}`
    : previewUrl;

  return (
    <div className="page">
      <header className="page__head">
        <div>
          <h1>Detection</h1>
          <p className="page__sub">
            Upload an image or run a demo frame to detect and count people.
          </p>
        </div>
        {result ? (
          <span className="status status--ok">Analysed at {formatTimestamp(result.timestamp)}</span>
        ) : null}
      </header>

      <ErrorMessage error={error} onDismiss={() => setError(null)} />

      <div className="layout">
        <div className="layout__col">
          <ImageUploader
            samples={SAMPLE_IMAGES}
            onDetect={handleDetect}
            busy={busy}
            onError={setError}
          />
        </div>

        <div className="layout__col">
          <section className="panel">
            <header className="panel__head">
              <h2>Result{sourceLabel ? ` — ${sourceLabel}` : ''}</h2>
              {result ? (
                <div className="result-toggles">
                  <label className="toggle">
                    <input
                      type="checkbox"
                      checked={showBoxes}
                      onChange={(event) => setShowBoxes(event.target.checked)}
                    />
                    Boxes
                  </label>
                  <label className="toggle">
                    <input
                      type="checkbox"
                      checked={thresholdEnabled}
                      onChange={(event) => setThresholdEnabled(event.target.checked)}
                      disabled={busy}
                    />
                    Confidence filter
                  </label>
                  {thresholdEnabled ? (
                    <div className="confidence-slider">
                      <div className="confidence-slider__row">
                        <span className="confidence-slider__label">Min confidence</span>
                        <span className="confidence-slider__value">{thresholdPercent}%</span>
                      </div>
                      <input
                        type="range"
                        min={0}
                        max={100}
                        step={1}
                        value={thresholdPercent}
                        disabled={busy}
                        style={{ ['--p']: `${thresholdPercent}%` }}
                        onChange={(event) => setThreshold(Number(event.target.value) / 100)}
                      />
                      <p className="confidence-slider__hint">
                        Detections below this value are discarded after inference. Only the
                        current request is affected; the server's default threshold is unchanged.
                      </p>
                    </div>
                  ) : null}
                  {hasAnnotation ? (
                    <div className="segmented" role="group" aria-label="Image view">
                      <button
                        type="button"
                        className={`segmented__btn${view === 'overlay' ? ' is-active' : ''}`}
                        onClick={() => setView('overlay')}
                      >
                        Client overlay
                      </button>
                      <button
                        type="button"
                        className={`segmented__btn${view === 'annotated' ? ' is-active' : ''}`}
                        onClick={() => setView('annotated')}
                      >
                        Server annotated
                      </button>
                    </div>
                  ) : null}
                </div>
              ) : null}
            </header>

            {busy ? <Spinner label="Running detection…" /> : null}

            {!busy && !result && !error ? (
              <p className="empty-note">
                No result yet. Choose an image on the left, then press{' '}
                <strong>Detect people</strong>. Clicking a demo image runs detection
                immediately.
              </p>
            ) : null}

            {result && src ? (
              view === 'annotated' && hasAnnotation ? (
                <div className="canvas-wrap">
                  <img src={src} alt={`Annotated result for ${sourceLabel || 'image'}`} className="canvas-wrap__img" />
                </div>
              ) : (
                <DetectionCanvas
                  src={src}
                  detections={result.detections}
                  imageWidth={result.image_width}
                  imageHeight={result.image_height}
                  showBoxes={showBoxes}
                />
              )
            ) : null}

            {result ? (
              <>
                <div className="stats">
                  <CountCard
                    count={result.count}
                    imageWidth={result.image_width}
                    imageHeight={result.image_height}
                  />
                  <ConfidenceCard
                    averageConfidence={result.average_confidence}
                    detectionCount={result.count}
                  />
                  <ProcessingTime
                    processingTimeMs={result.processing_time_ms}
                    totalRequestMs={result.total_request_ms}
                  />
                </div>

                <h3>Detections</h3>
                <DetectionTable detections={result.detections} />

                <p className="footnote">
                  Inference time covers the model call only; this request took{' '}
                  {formatMs(result.total_request_ms)} end to end, including decoding,
                  annotation and HTTP overhead. Bounding boxes are reported in original
                  image coordinates ({result.image_width}×{result.image_height}) as
                  [x1, y1, x2, y2].
                </p>
              </>
            ) : null}
          </section>
        </div>
      </div>
    </div>
  );
}
