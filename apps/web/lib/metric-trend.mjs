// @ts-check

const WIDTH = 720;
const HEIGHT = 220;
const PADDING = 32;
const MAX_POINTS = 60;

/**
 * @typedef {object} MetricTrendSample
 * @property {string} id
 * @property {string} metric_name
 * @property {string | number} metric_value
 * @property {string | null} unit
 * @property {string} recorded_at
 */

/**
 * @typedef {{ status: "insufficient" } | { status: "mixed-metric" } | { status: "mixed-unit" } | {
 *   status: "ready";
 *   metricName: string;
 *   unit: string | null;
 *   count: number;
 *   min: number;
 *   max: number;
 *   width: number;
 *   height: number;
 *   padding: number;
 *   points: Array<{ id: string; value: number; recordedAt: string; x: number; y: number }>;
 * }} MetricTrendResult
 */

/**
 * Build a deterministic SVG series from persisted API samples.
 * Mixed metrics/units are rejected instead of being plotted on a misleading scale.
 * The horizontal coordinate is proportional to elapsed time; identical timestamps
 * fall back to original sample order so a flat time range remains drawable.
 *
 * @param {readonly MetricTrendSample[]} metrics
 * @returns {MetricTrendResult}
 */
export function buildMetricTrend(metrics) {
  if (!Array.isArray(metrics) || metrics.length === 0) {
    return { status: "insufficient" };
  }

  const metricNames = new Set(
    metrics.map((sample) =>
      typeof sample.metric_name === "string" ? sample.metric_name.trim() : "",
    ),
  );
  if (metricNames.size !== 1 || metricNames.has("")) {
    return { status: "mixed-metric" };
  }

  const units = new Set(
    metrics.map((sample) => {
      const unit = typeof sample.unit === "string" ? sample.unit.trim() : "";
      return unit || null;
    }),
  );
  if (units.size !== 1) {
    return { status: "mixed-unit" };
  }

  const samples = [];
  for (let order = 0; order < metrics.length; order += 1) {
    const metric = metrics[order];
    if (metric === undefined) {
      continue;
    }

    const value =
      typeof metric.metric_value === "number"
        ? metric.metric_value
        : typeof metric.metric_value === "string" && metric.metric_value.trim() !== ""
          ? Number(metric.metric_value)
          : Number.NaN;
    const timestamp =
      typeof metric.recorded_at === "string"
        ? Date.parse(metric.recorded_at)
        : Number.NaN;

    if (!Number.isFinite(value) || !Number.isFinite(timestamp)) {
      continue;
    }

    samples.push({
      id: String(metric.id),
      value,
      timestamp,
      recordedAt: metric.recorded_at,
      order,
    });
  }

  samples.sort(
    (left, right) => left.timestamp - right.timestamp || left.order - right.order,
  );

  const plottedSamples = samples.slice(-MAX_POINTS);
  if (plottedSamples.length < 2) {
    return { status: "insufficient" };
  }

  const values = plottedSamples.map((sample) => sample.value);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const valueRange = max - min;
  const firstTimestamp = plottedSamples[0].timestamp;
  const timestampRange =
    plottedSamples[plottedSamples.length - 1].timestamp - firstTimestamp;
  const plotWidth = WIDTH - 2 * PADDING;
  const plotHeight = HEIGHT - 2 * PADDING;

  const points = plottedSamples.map((sample, index) => {
    const normalizedTime =
      timestampRange === 0
        ? index / (plottedSamples.length - 1)
        : (sample.timestamp - firstTimestamp) / timestampRange;
    const x = PADDING + normalizedTime * plotWidth;
    const normalizedValue =
      valueRange === 0 ? 0.5 : (sample.value - min) / valueRange;
    const y = PADDING + (1 - normalizedValue) * plotHeight;

    return {
      id: sample.id,
      value: sample.value,
      recordedAt: sample.recordedAt,
      x: Number(x.toFixed(2)),
      y: Number(y.toFixed(2)),
    };
  });

  return {
    status: "ready",
    metricName: Array.from(metricNames)[0],
    unit: Array.from(units)[0],
    count: points.length,
    min,
    max,
    width: WIDTH,
    height: HEIGHT,
    padding: PADDING,
    points,
  };
}
