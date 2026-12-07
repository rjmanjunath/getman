import { useEffect, useState } from "react";

import {
    historicalMonitoringRequest
} from "../auth/sessionStore";

import {
    parseHistory
} from "../monitoring/history";

import type {
    HistoryResult
} from "../monitoring/history";

import HistoryChart from "../monitoring/HistoryChart";

import "../monitoring/gas-consumption.css";

const DEVICES = Array.from(
    { length: 5 },
    (_, index) =>
        `DEMO-${String(index + 1).padStart(3, "0")}`
);

function formatTime(value: string) {
    return new Date(value).toLocaleString("en-IN", {
        timeZone: "Asia/Kolkata",
        hour12: false
    });
}

function exportCsv(result: HistoryResult) {
    const header = [
        "device_id",
        "recorded_at_utc",
        "gas_level_percent",
        "tank_pressure_bar",
        "line_pressure_bar",
        "gas_detector_raw",
        "power_level"
    ];

    const rows = result.samples.map(sample => [
        result.device_id,
        sample.recorded_at,
        sample.gas_level_percent,
        sample.tank_pressure_bar,
        sample.line_pressure_bar,
        sample.gas_detector_raw,
        sample.power_level
    ].join(","));

    const blob = new Blob(
        [[header.join(","), ...rows].join("\n")],
        { type: "text/csv;charset=utf-8" }
    );

    const url = URL.createObjectURL(blob);

    const link = document.createElement("a");

    link.href = url;
    link.download =
        `${result.device_id}-history-${result.hours}h.csv`;

    document.body.appendChild(link);

    link.click();
    link.remove();

    setTimeout(
        () => URL.revokeObjectURL(url),
        1000
    );
}

export default function GasConsumption() {
    const [device, setDevice] = useState("DEMO-001");
    const [hours, setHours] = useState(24);
    const [refresh, setRefresh] = useState(0);

    const [result, setResult] =
        useState<HistoryResult | null>(null);

    const [status, setStatus] =
        useState("Loading historical telemetry…");

    const [busy, setBusy] = useState(true);

    useEffect(() => {
        let active = true;
        let timer: ReturnType<typeof setTimeout>;

        setResult(null);

        async function load() {
            setBusy(true);
            setStatus("Loading historical telemetry…");

            try {
                const response =
                    await historicalMonitoringRequest(
                        device,
                        hours
                    );

                const data = parseHistory(
                    response,
                    device,
                    hours
                );

                if (active) {
                    setResult(data);

                    setStatus(
                        "Retrieved " +
                        new Date().toLocaleTimeString(
                            "en-IN",
                            { timeZone: "Asia/Kolkata" }
                        ) + " IST"
                    );
                }

            } catch {
                if (active) {
                    setResult(null);
                    setStatus("Historical telemetry unavailable");
                }

            } finally {
                if (active) {
                    setBusy(false);

                    timer = setTimeout(
                        () => void load(),
                        60000
                    );
                }
            }
        }

        void load();

        return () => {
            active = false;
            clearTimeout(timer);
        };

    }, [device, hours, refresh]);

    const current =
        result?.device_id === device &&
        result.hours === hours
            ? result
            : null;

    const samples = current?.samples ?? [];

    const first = samples[0];
    const last = samples[samples.length - 1];

    const netReduction = first && last
        ? first.gas_level_percent -
            last.gas_level_percent
        : null;

    return (
        <section className="sa-card gas-consumption">

            <h2>Gas Consumption</h2>

            <p className="history-notice">
                Local simulation data.
                Gas level changes are expressed in
                percentage points, not kilograms or litres.
            </p>

            <div className="history-controls">

                <label>
                    Device

                    <select
                        value={device}
                        onChange={event =>
                            setDevice(event.target.value)
                        }
                    >
                        {DEVICES.map(id =>
                            <option key={id} value={id}>
                                {id}
                            </option>
                        )}
                    </select>
                </label>

                <label>
                    Historical period

                    <select
                        value={hours}
                        onChange={event =>
                            setHours(Number(event.target.value))
                        }
                    >
                        {[1, 6, 12, 24, 48, 168].map(value =>
                            <option key={value} value={value}>
                                {value === 168
                                    ? "7 days"
                                    : `${value} hours`}
                            </option>
                        )}
                    </select>
                </label>

                <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                        setRefresh(value => value + 1)
                    }
                >
                    Refresh
                </button>

                <button
                    type="button"
                    disabled={!current || samples.length === 0}
                    onClick={() =>
                        current && exportCsv(current)
                    }
                >
                    Export CSV
                </button>

            </div>

            <p role="status">{status}</p>

            {current?.truncated &&
                <p role="alert">
                    Sample limit reached.
                    Only the latest readings are displayed.
                </p>
            }

            <div className="history-metrics">

                <div>
                    <span>First recorded gas level</span>
                    <strong>
                        {first
                            ? `${first.gas_level_percent.toFixed(2)}%`
                            : "—"}
                    </strong>
                </div>

                <div>
                    <span>Latest historical gas level</span>
                    <strong>
                        {last
                            ? `${last.gas_level_percent.toFixed(2)}%`
                            : "—"}
                    </strong>
                </div>

                <div>
                    <span>Net level reduction</span>
                    <strong>
                        {netReduction !== null
                            ? `${netReduction.toFixed(2)} pp`
                            : "—"}
                    </strong>
                </div>

                <div>
                    <span>Recorded samples</span>
                    <strong>{samples.length}</strong>
                </div>

            </div>

            {last &&
                <p>
                    Last historical reading:
                    {" "}{formatTime(last.recorded_at)} IST
                </p>
            }

            <HistoryChart
                title="Gas level trend"
                unit="%"
                metric="gas_level_percent"
                maximum={100}
                color="#15803d"
                samples={samples}
            />

            <HistoryChart
                title="Tank pressure trend"
                unit="bar"
                metric="tank_pressure_bar"
                maximum={20}
                color="#2563eb"
                samples={samples}
            />

            <HistoryChart
                title="Line pressure trend"
                unit="bar"
                metric="line_pressure_bar"
                maximum={2}
                color="#7c3aed"
                samples={samples}
            />

            <h3>Recent historical readings</h3>

            <div className="history-table-wrap">
                <table className="history-table">
                    <thead>
                        <tr>
                            <th>Timestamp (IST)</th>
                            <th>Gas level (%)</th>
                            <th>Tank (bar)</th>
                            <th>Line (bar)</th>
                            <th>Power (%)</th>
                        </tr>
                    </thead>

                    <tbody>
                        {samples.slice(-20).reverse().map(row =>
                            <tr key={row.recorded_at}>
                                <td>{formatTime(row.recorded_at)}</td>
                                <td>{row.gas_level_percent.toFixed(2)}</td>
                                <td>{row.tank_pressure_bar.toFixed(3)}</td>
                                <td>{row.line_pressure_bar.toFixed(4)}</td>
                                <td>{row.power_level}</td>
                            </tr>
                        )}

                        {samples.length === 0 &&
                            <tr>
                                <td colSpan={5}>
                                    No readings available.
                                </td>
                            </tr>
                        }
                    </tbody>
                </table>
            </div>

            <small>
                Historical data refreshes every 60 seconds.
                Missing readings are not interpolated.
            </small>

        </section>
    );
}
