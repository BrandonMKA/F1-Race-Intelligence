import { useMemo } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatLapTime } from "../utils/formatters";

const chartColors = [
  "#e10600",
  "#38bdf8",
  "#facc15",
  "#a78bfa",
];

function buildLapChartData(laps, selectedDriverCodes) {
  const lapsByNumber = new Map();

  for (const lap of laps) {
    if (!selectedDriverCodes.includes(lap.driver_code)) {
      continue;
    }

    const lapNumber = Number(lap.lap_number);
    const lapTime = Number(lap.lap_time_ms);

    if (!Number.isFinite(lapNumber)) {
      continue;
    }

    if (!lapsByNumber.has(lapNumber)) {
      lapsByNumber.set(lapNumber, {
        lapNumber,
      });
    }

    const isValidLapTime =
      Number.isFinite(lapTime) &&
      lapTime > 0;

    const isPitLap =
      Boolean(lap.pit_in) ||
      Boolean(lap.pit_out);

    lapsByNumber.get(lapNumber)[lap.driver_code] =
      isValidLapTime && !isPitLap
        ? lapTime
        : null;
  }

  return [...lapsByNumber.values()].sort(
    (first, second) =>
      first.lapNumber - second.lapNumber
  );
}

function LapTimeTooltip({ active, payload, label }) {
  if (!active || !payload?.length) {
    return null;
  }

  const validEntries = payload.filter(
    (entry) =>
      Number.isFinite(Number(entry.value)) &&
      Number(entry.value) > 0
  );

  if (validEntries.length === 0) {
    return null;
  }

  return (
    <div className="chart-tooltip">
      <strong>Lap {label}</strong>

      {validEntries.map((entry) => (
        <div key={entry.dataKey} className="tooltip-row">
          <span>{entry.dataKey}</span>
          <span>{formatLapTime(entry.value)}</span>
        </div>
      ))}
    </div>
  );
}

export default function LapTimeChart({
  laps,
  selectedDriverCodes,
}) {
  const chartData = useMemo(
    () =>
      buildLapChartData(
        laps,
        selectedDriverCodes
      ),
    [laps, selectedDriverCodes]
  );

  return (
    <section className="data-panel chart-panel data-panel-wide">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">Race pace</p>
          <h3>Lap-time comparison</h3>
        </div>
      </div>

      {!chartData.some(row => selectedDriverCodes.some(code => row[code] != null)) ? (
        <div className="chart-empty-state">
          No observed lap times for selected drivers.
        </div>
      ) : (
        <div className="chart-container">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart
              data={chartData}
              margin={{
                top: 15,
                right: 20,
                left: 20,
                bottom: 5,
              }}
            >
              <CartesianGrid
                stroke="rgba(255, 255, 255, 0.08)"
                vertical={false}
              />

              <XAxis
                dataKey="lapNumber"
                tickLine={false}
                axisLine={false}
                label={{
                  value: "Lap",
                  position: "insideBottom",
                  offset: -2,
                }}
              />

              <YAxis
                tickFormatter={formatLapTime}
                tickLine={false}
                axisLine={false}
                width={78}
                domain={["auto", "auto"]}
              />

              <Tooltip content={<LapTimeTooltip />} />
              <Legend />

              {selectedDriverCodes.map(
                (driverCode, index) => (
                  <Line
                    key={driverCode}
                    type="monotone"
                    dataKey={driverCode}
                    stroke={
                      chartColors[
                        index % chartColors.length
                      ]
                    }
                    strokeWidth={2}
                    dot={false}
                    connectNulls={false}
                    isAnimationActive={false}
                  />
                )
              )}
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}