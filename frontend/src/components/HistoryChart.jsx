import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { formatMs, formatTimestamp } from '../utils/formatters.js';

/**
 * Two views of the same history series: person count per detection over time,
 * and inference time per detection. Records arrive newest-first from the API,
 * so the series is reversed to read left-to-right in chronological order.
 */
export default function HistoryChart({ records = [] }) {
  if (records.length === 0) {
    return <p className="empty-note">No records to chart yet. Run a detection first.</p>;
  }

  const data = [...records]
    .reverse()
    .map((record, index) => ({
      index: index + 1,
      label: formatTimestamp(record.timestamp),
      person_count: record.person_count,
      confidence: record.average_confidence,
      processing_time_ms: Number(record.processing_time_ms.toFixed(1)),
    }));

  return (
    <div className="charts">
      <figure className="chart">
        <figcaption>People detected per image (chronological)</figcaption>
        <ResponsiveContainer width="100%" height={220}>
          <BarChart data={data} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e3e6ea" vertical={false} />
            <XAxis dataKey="index" tick={{ fontSize: 11 }} stroke="#9aa3af" />
            <YAxis allowDecimals={false} tick={{ fontSize: 11 }} stroke="#9aa3af" />
            <Tooltip
              formatter={(value, _name, item) => [`${value} people`, item?.payload?.label]}
              labelFormatter={(value) => `Detection #${value}`}
            />
            <Bar dataKey="person_count" fill="#1d4ed8" radius={[3, 3, 0, 0]} name="People" />
          </BarChart>
        </ResponsiveContainer>
      </figure>

      <figure className="chart">
        <figcaption>Average confidence and inference time per image</figcaption>
        <ResponsiveContainer width="100%" height={220}>
          <LineChart data={data} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e3e6ea" vertical={false} />
            <XAxis dataKey="index" tick={{ fontSize: 11 }} stroke="#9aa3af" />
            <YAxis yAxisId="confidence" domain={[0, 1]} tick={{ fontSize: 11 }} stroke="#9aa3af" />
            <YAxis yAxisId="time" orientation="right" tick={{ fontSize: 11 }} stroke="#9aa3af" />
            <Tooltip
              formatter={(value, name) => (name === 'Confidence' ? Number(value).toFixed(3) : formatMs(value))}
              labelFormatter={(value) => `Detection #${value}`}
            />
            <Line
              yAxisId="confidence"
              type="monotone"
              dataKey="confidence"
              stroke="#10b981"
              strokeWidth={2}
              dot={false}
              name="Confidence"
              connectNulls
            />
            <Line
              yAxisId="time"
              type="monotone"
              dataKey="processing_time_ms"
              stroke="#f59e0b"
              strokeWidth={2}
              dot={false}
              name="Inference ms"
            />
          </LineChart>
        </ResponsiveContainer>
      </figure>
    </div>
  );
}
