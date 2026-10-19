import { formatConfidence, formatPercent } from '../utils/formatters.js';

/** Per-detection table for the current result. */
export default function DetectionTable({ detections = [] }) {
  if (detections.length === 0) {
    return (
      <p className="empty-note">
        No people were detected in this image. Try a less cluttered scene or lower
        CONFIDENCE_THRESHOLD in <code>backend/.env</code>.
      </p>
    );
  }

  const lowest = Math.min(...detections.map((d) => d.confidence));

  return (
    <div className="table-scroll">
      <table className="table">
        <caption className="visually-hidden">Detections in the current image</caption>
        <thead>
          <tr>
            <th scope="col">#</th>
            <th scope="col">Class</th>
            <th scope="col">Confidence</th>
            <th scope="col">Bounding box (x1, y1, x2, y2)</th>
            <th scope="col">Size (px)</th>
          </tr>
        </thead>
        <tbody>
          {detections.map((detection, index) => {
            const [x1, y1, x2, y2] = detection.bbox;
            // Flag the weakest box: it is the most likely false positive.
            const isWeakest = detection.confidence === lowest && detections.length > 1;
            return (
              <tr key={`${detection.bbox.join('-')}-${index}`}>
                <td>{index + 1}</td>
                <td>
                  <span className="chip">{detection.class_name}</span>
                </td>
                <td>
                  {formatConfidence(detection.confidence)}
                  <span className="muted"> ({formatPercent(detection.confidence)})</span>
                  {isWeakest ? <span className="chip chip--warn">lowest</span> : null}
                </td>
                <td className="mono">
                  {x1}, {y1}, {x2}, {y2}
                </td>
                <td className="mono">
                  {Math.round(x2 - x1)} × {Math.round(y2 - y1)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
