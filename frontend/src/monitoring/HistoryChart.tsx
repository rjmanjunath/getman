import type { HistorySample } from "./history";

type Metric =
    | "gas_level_percent"
    | "tank_pressure_bar"
    | "line_pressure_bar";

type Props = {
    title: string;
    unit: string;
    metric: Metric;
    maximum: number;
    color: string;
    samples: readonly HistorySample[];
};

export default function HistoryChart({
    title,
    unit,
    metric,
    maximum,
    color,
    samples
}: Props) {

    const firstSample = samples[0];
    const lastSample = samples[samples.length - 1];

    if (!firstSample || !lastSample) {
        return (
            <section className="history-chart">
                <h3>{title}</h3>
                <p>No historical readings available.</p>
            </section>
        );
    }

    const left = 58;
    const right = 780;
    const top = 20;
    const bottom = 215;

    const first = Date.parse(
        firstSample.recorded_at
    );

    const last = Date.parse(
        lastSample.recorded_at
    );

    const duration = Math.max(1, last - first);

    const points = samples.map(sample => ({
        x: samples.length === 1
            ? (left + right) / 2
            : left + (
                (Date.parse(sample.recorded_at) - first)
                / duration
            ) * (right - left),

        y: bottom - (
            sample[metric] / maximum
        ) * (bottom - top),

        time: Date.parse(sample.recorded_at),
        value: sample[metric]
    }));

    const path = points.map((point, index) => {
        const previous = points[index - 1];

        const move = !previous ||
            point.time - previous.time > 180000;

        return `${move ? "M" : "L"}${point.x.toFixed(2)} ${point.y.toFixed(2)}`;
    }).join(" ");

    const ticks = [0, 1, 2, 3, 4].map(
        n => maximum * n / 4
    );

    const timeLabel = (timestamp: number) =>
        new Date(timestamp).toLocaleString("en-IN", {
            timeZone: "Asia/Kolkata",
            day: "2-digit",
            month: "short",
            hour: "2-digit",
            minute: "2-digit",
            hour12: false
        });

    return (
        <section className="history-chart">
            <h3>{title}</h3>

            <svg
                viewBox="0 0 800 250"
                role="img"
                aria-label={`${title}, ${samples.length} readings`}
            >
                {ticks.map(tick => {
                    const y = bottom -
                        tick / maximum * (bottom - top);

                    return (
                        <g key={tick}>
                            <line
                                x1={left}
                                x2={right}
                                y1={y}
                                y2={y}
                                stroke="#cbd5e1"
                                strokeDasharray="4 4"
                            />

                            <text
                                x={left - 8}
                                y={y + 4}
                                textAnchor="end"
                                fontSize="11"
                                fill="currentColor"
                            >
                                {Number(tick.toFixed(2))}
                                {unit === "%" ? "%" : ""}
                            </text>
                        </g>
                    );
                })}

                <path
                    d={path}
                    fill="none"
                    stroke={color}
                    strokeWidth="2.5"
                    strokeLinejoin="round"
                />

                {points.length <= 100 &&
                    points.map((point, index) => (
                        <circle
                            key={index}
                            cx={point.x}
                            cy={point.y}
                            r="2.5"
                            fill={color}
                        >
                            <title>
                                {timeLabel(point.time)}
                                {" — "}
                                {point.value}
                                {" "}{unit}
                            </title>
                        </circle>
                    ))
                }

                <text
                    x={left}
                    y="240"
                    fontSize="11"
                    fill="currentColor"
                >
                    {timeLabel(first)}
                </text>

                {samples.length > 1 &&
                    <text
                        x={right}
                        y="240"
                        textAnchor="end"
                        fontSize="11"
                        fill="currentColor"
                    >
                        {timeLabel(last)}
                    </text>
                }
            </svg>

            <small>
                {samples.length} readings · IST · {unit}
            </small>
        </section>
    );
}
