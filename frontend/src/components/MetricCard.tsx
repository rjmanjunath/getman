/**
 * GETMAN V1 - Reusable Dashboard Metric Card
 * Presentation only; never calculates authorization or safety status.
 */
type MetricTone = "neutral" | "normal" | "low" | "critical" | "offline";

type Props = {
    label: string;
    value: number | string;
    tone?: MetricTone;
    description?: string;
};

export default function MetricCard({
    label, value, tone = "neutral", description,
}: Props) {
    return (
        <article className={`metric-card metric-${tone}`}>
            <h3 className="metric-label">{label}</h3>
            <p className="metric-value">{value}</p>
            {/* Text labels ensure status is not conveyed by color alone. */}
            {description && <p className="metric-description">{description}</p>}
        </article>
    );
}
