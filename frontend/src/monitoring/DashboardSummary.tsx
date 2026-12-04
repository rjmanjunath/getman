import type { Device } from "./telemetry";
import { summarizeDevices } from "./telemetry";
import "./dashboard-summary.css";

export default function DashboardSummary({
  rows,
  available,
}: {
  rows: readonly Device[];
  available: boolean;
}) {
  const summary = summarizeDevices(rows);

  const metrics = [
    ["Total devices", summary.total],
    ["Configured devices", summary.configured],
    ["Configuration incomplete", summary.incomplete],
    ["Online devices", summary.online],
    ["Offline devices", summary.offline],
    ["Unknown connectivity", summary.unknownConnectivity],
    ["Low gas level", summary.low],
    ["Critical gas level", summary.critical],
  ] as const;

  return (
    <section
      className="gm-monitor-summary"
      aria-label="Device monitoring summary"
    >
      {!available && (
        <p role="status">
          Device totals are unavailable until telemetry is retrieved.
        </p>
      )}

      <div className="gm-monitor-grid">
        {metrics.map(([label, value]) => (
          <article className="gm-monitor-metric" key={label}>
            <span>{label}</span>
            <strong>{available ? value : "—"}</strong>
          </article>
        ))}
      </div>
    </section>
  );
}
