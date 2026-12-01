import test from "node:test";
import assert from "node:assert/strict";
import { buildMetricTrend } from "./metric-trend.mjs";

function sample(id, metric_name, metric_value, recorded_at, unit = "%") {
  return { id, metric_name, metric_value, recorded_at, unit };
}

test("builds a chronological numeric series from API samples without mutating input", () => {
  const late = sample("c", "cpu.utilization", 30, "2026-12-01T10:03:00Z");
  const early = sample("a", "cpu.utilization", "10.5", "2026-12-01T10:01:00Z");
  const middle = sample("b", "cpu.utilization", 20, "2026-12-01T10:02:00Z");
  const input = [late, early, middle];

  const trend = buildMetricTrend(input);

  assert.equal(trend.status, "ready");
  if (trend.status !== "ready") return;
  assert.deepEqual(trend.points.map((point) => point.id), ["a", "b", "c"]);
  assert.equal(trend.metricName, "cpu.utilization");
  assert.equal(trend.unit, "%");
  assert.equal(trend.count, 3);
  assert.equal(trend.min, 10.5);
  assert.equal(trend.max, 30);
  assert.equal(trend.points[0].x, trend.padding);
  assert.equal(trend.points.at(-1).x, trend.width - trend.padding);
  assert.deepEqual(input.map((item) => item.id), ["c", "a", "b"]);
});

test("spaces the time axis proportionally to elapsed time", () => {
  const trend = buildMetricTrend([
    sample("a", "cpu.utilization", 10, "2026-12-01T10:00:00Z"),
    sample("b", "cpu.utilization", 20, "2026-12-01T10:01:00Z"),
    sample("c", "cpu.utilization", 30, "2026-12-01T11:00:00Z"),
  ]);

  assert.equal(trend.status, "ready");
  if (trend.status !== "ready") return;
  const plotWidth = trend.width - 2 * trend.padding;
  const expectedMiddleX = trend.padding + (1 / 60) * plotWidth;
  assert.equal(trend.points[1].x, Number(expectedMiddleX.toFixed(2)));
  assert.ok(trend.points[1].x < trend.padding + plotWidth / 2);
});

test("uses original sample order when every timestamp is identical", () => {
  const input = [
    sample("sample-z", "cpu.utilization", 10, "2026-12-01T10:00:00Z"),
    sample("sample-a", "cpu.utilization", 20, "2026-12-01T10:00:00Z"),
    sample("sample-m", "cpu.utilization", 30, "2026-12-01T10:00:00Z"),
  ];
  const trend = buildMetricTrend(input);

  assert.equal(trend.status, "ready");
  if (trend.status !== "ready") return;
  assert.deepEqual(
    trend.points.map((point) => point.id),
    ["sample-z", "sample-a", "sample-m"],
  );
  assert.deepEqual(
    trend.points.map((point) => point.x),
    [trend.padding, trend.width / 2, trend.width - trend.padding],
  );
});

test("refuses to compare different metric names", () => {
  const trend = buildMetricTrend([
    sample("a", "cpu.utilization", 20, "2026-12-01T10:00:00Z"),
    sample("b", "memory.utilization", 40, "2026-12-01T10:01:00Z"),
  ]);

  assert.deepEqual(trend, { status: "mixed-metric" });
});

test("refuses to compare samples with different units", () => {
  const trend = buildMetricTrend([
    sample("a", "temperature", 20, "2026-12-01T10:00:00Z", "°C"),
    sample("b", "temperature", 68, "2026-12-01T10:01:00Z", "°F"),
  ]);

  assert.deepEqual(trend, { status: "mixed-unit" });
});

test("ignores non-numeric values and invalid timestamps", () => {
  const trend = buildMetricTrend([
    sample("a", "cpu.utilization", "not-a-number", "2026-12-01T10:00:00Z"),
    sample("b", "cpu.utilization", 20, "not-a-date"),
    sample("c", "cpu.utilization", 30, "2026-12-01T10:02:00Z"),
  ]);

  assert.deepEqual(trend, { status: "insufficient" });
});

test("centers a flat series instead of dividing by zero", () => {
  const trend = buildMetricTrend([
    sample("a", "cpu.utilization", 5, "2026-12-01T10:00:00Z"),
    sample("b", "cpu.utilization", 5, "2026-12-01T10:01:00Z"),
  ]);

  assert.equal(trend.status, "ready");
  if (trend.status !== "ready") return;
  assert.equal(trend.min, 5);
  assert.equal(trend.max, 5);
  assert.ok(trend.points.every((point) => point.y === trend.height / 2));
});

test("caps the chart at the latest 60 valid samples", () => {
  const samples = Array.from({ length: 61 }, (_, index) =>
    sample(
      `sample-${String(index).padStart(2, "0")}`,
      "cpu.utilization",
      index,
      new Date(Date.UTC(2026, 0, index + 1)).toISOString(),
    ),
  ).reverse();

  const trend = buildMetricTrend(samples);

  assert.equal(trend.status, "ready");
  if (trend.status !== "ready") return;
  assert.equal(trend.count, 60);
  assert.equal(trend.points[0].id, "sample-01");
  assert.equal(trend.points.at(-1).id, "sample-60");
});
