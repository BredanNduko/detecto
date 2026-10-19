import { formatConfidence, formatMs, formatPercent } from '../utils/formatters.js';

/** Small labelled metric card used across both pages. */
export default function StatCard({ label, value, sub, tone = 'default', icon = null }) {
  return (
    <div className={`stat stat--${tone}`}>
      <span className="stat__label">
        {icon ? <span aria-hidden="true">{icon}</span> : null}
        {label}
      </span>
      <strong className="stat__value">{value}</strong>
      {sub ? <span className="stat__sub">{sub}</span> : null}
    </div>
  );
}

/** Total people detected in the current result. */
export function CountCard({ count, imageWidth, imageHeight }) {
  return (
    <StatCard
      label="People detected"
      value={count}
      sub={imageWidth && imageHeight ? `${imageWidth} × ${imageHeight} px` : null}
      tone={count > 0 ? 'accent' : 'muted'}
    />
  );
}

/** Average confidence, with an explicit presentation for the null case. */
export function ConfidenceCard({ averageConfidence, detectionCount }) {
  const hasValue = averageConfidence !== null && averageConfidence !== undefined;
  return (
    <StatCard
      label="Average confidence"
      value={hasValue ? formatConfidence(averageConfidence) : '—'}
      sub={
        hasValue
          ? `${formatPercent(averageConfidence)} across ${detectionCount} detection${detectionCount === 1 ? '' : 's'}`
          : 'No detections in this image'
      }
      tone={hasValue && averageConfidence >= 0.7 ? 'good' : 'default'}
      icon="◈"
    />
  );
}

/** Inference time, reported separately from total request time. */
export function ProcessingTime({ processingTimeMs, totalRequestMs, resized }) {
  return (
    <StatCard
      label="Inference time"
      value={formatMs(processingTimeMs)}
      sub={
        <>
          Total request {formatMs(totalRequestMs)}
          {resized ? ' · image downscaled for speed' : ''}
        </>
      }
      icon="◷"
    />
  );
}
