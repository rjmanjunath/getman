/** GETMAN V1 - Synthetic Device Status Distribution. */
import { adminDashboardDemo as demo } from "../demo/adminDashboardDemo";

export default function DeviceStatusChart() {
    const d = demo.devices;
    const segments = [
        { label: "Normal", count: d.normal, tone: "normal" },
        { label: "Low", count: d.low, tone: "low" },
        { label: "Critical", count: d.critical, tone: "critical" },
        { label: "Offline", count: d.offline, tone: "offline" },
    ];
    // Reject inconsistent totals rather than displaying misleading data.
    if (d.total <= 0 || segments.reduce((sum, s) => sum + s.count, 0) !== d.total) {
        return <p role="status">Distribution unavailable.</p>;
    }
    return (
        <section className="status-chart" aria-labelledby="distribution-title">
            <h2 id="distribution-title">Device Status Distribution</h2>
            <div className="status-chart-bar" aria-hidden="true">
                {segments.map(s => <div key={s.tone}
                    className={`status-segment status-${s.tone}`}
                    style={{ width: `${100 * s.count / d.total}%` }} />)}
            </div>
            <ul className="status-chart-legend">
                {segments.map(s => <li key={s.tone}>
                    {s.label}: {s.count} ({(100 * s.count / d.total).toFixed(1)}%)
                </li>)}
            </ul>
        </section>
    );
}
