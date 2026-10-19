import { useEffect, useRef } from 'react';
import { formatConfidence } from '../utils/formatters.js';

const COLORS = ['#1d4ed8', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#14b8a6'];

/**
 * Draws bounding boxes on a canvas layered over the image.
 *
 * Coordinate correctness is the whole point of this component:
 *   displayed_px = original_px * (image.clientWidth / image.naturalWidth)
 * The scale is recomputed on every redraw, and a ResizeObserver re-runs the
 * draw whenever the container changes size, so boxes stay aligned during
 * responsive resizing. The image keeps its aspect ratio (max-width: 100%,
 * height: auto), so a single uniform scale factor is sufficient.
 */
export default function DetectionCanvas({ src, detections = [], imageWidth, imageHeight, showBoxes = true }) {
  const wrapperRef = useRef(null);
  const canvasRef = useRef(null);
  const imageRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const image = imageRef.current;
    if (!canvas || !image) return undefined;

    const draw = () => {
      const displayWidth = image.clientWidth;
      const displayHeight = image.clientHeight;
      if (!displayWidth || !displayHeight) return;

      // Match the backing store to the device pixel ratio so lines stay crisp.
      const dpr = window.devicePixelRatio || 1;
      canvas.width = Math.round(displayWidth * dpr);
      canvas.height = Math.round(displayHeight * dpr);
      canvas.style.width = `${displayWidth}px`;
      canvas.style.height = `${displayHeight}px`;

      const ctx = canvas.getContext('2d');
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, displayWidth, displayHeight);

      if (!showBoxes) return;

      // Fall back to the natural size when the API did not report dimensions.
      const naturalWidth = imageWidth || image.naturalWidth;
      const naturalHeight = imageHeight || image.naturalHeight;
      if (!naturalWidth || !naturalHeight) return;

      const scaleX = displayWidth / naturalWidth;
      const scaleY = displayHeight / naturalHeight;

      const fontSize = Math.max(11, Math.round(displayWidth / 70));

      detections.forEach((detection, index) => {
        const [x1, y1, x2, y2] = detection.bbox;
        const color = COLORS[index % COLORS.length];
        const left = x1 * scaleX;
        const top = y1 * scaleY;
        const width = (x2 - x1) * scaleX;
        const height = (y2 - y1) * scaleY;

        ctx.lineWidth = 2;
        ctx.strokeStyle = color;
        ctx.strokeRect(left, top, width, height);

        const label = `${detection.class_name || 'person'} ${formatConfidence(detection.confidence)}`;
        ctx.font = `600 ${fontSize}px system-ui, sans-serif`;
        const textWidth = ctx.measureText(label).width;
        const boxHeight = fontSize + 8;
        // Flip the label below the top edge when it would be clipped.
        const labelTop = top - boxHeight < 0 ? top : top - boxHeight;

        ctx.fillStyle = color;
        ctx.fillRect(left, labelTop, textWidth + 10, boxHeight);
        ctx.fillStyle = '#ffffff';
        ctx.textBaseline = 'middle';
        ctx.fillText(label, left + 5, labelTop + boxHeight / 2);
      });
    };

    draw();
    const observer = new ResizeObserver(draw);
    if (wrapperRef.current) observer.observe(wrapperRef.current);
    window.addEventListener('resize', draw);
    image.addEventListener('load', draw);

    return () => {
      observer.disconnect();
      window.removeEventListener('resize', draw);
      image.removeEventListener('load', draw);
    };
  }, [src, detections, imageWidth, imageHeight, showBoxes]);

  return (
    <div className="canvas-wrap" ref={wrapperRef}>
      <img ref={imageRef} src={src} alt="Detection result" className="canvas-wrap__img" />
      <canvas ref={canvasRef} className="canvas-wrap__canvas" aria-hidden="true" />
      {showBoxes && detections.length === 0 ? (
        <span className="canvas-wrap__badge">No people detected</span>
      ) : null}
    </div>
  );
}
