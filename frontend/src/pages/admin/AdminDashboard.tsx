/** GETMAN V1 - ADMIN Dashboard (synthetic preview). */
import MetricCard from "../../components/MetricCard";
import { adminDashboardDemo as demo } from "../../demo/adminDashboardDemo";
import "../../styles/metrics.css";
import DeviceStatusChart from "../../components/DeviceStatusChart";
import "../../styles/status-chart.css";

export default function AdminDashboard() {
    const devices = demo.devices;
    return (
        <div className="admin-dashboard">
            <p role="status">Demonstration only - all values are fictional.</p>
            {/* Device status comes from the dataset, not UI calculations. */}
            <section aria-labelledby="device-overview">
                <h2 id="device-overview">Device Overview</h2>
                <div className="metric-grid">
                    <MetricCard label="Total devices" value={devices.total} />
                    <MetricCard label="Online" value={devices.online} tone="normal" />
                    <MetricCard label="Offline" value={devices.offline} tone="offline" />
                    <MetricCard label="Normal gas level" value={devices.normal} tone="normal" />
                    <MetricCard label="Low gas level" value={devices.low} tone="low" />
                    <MetricCard label="Critical gas level" value={devices.critical} tone="critical" />
                </div>
            </section>
            <DeviceStatusChart />
            {/* Auction and task lifecycle overview. */}
            <section aria-labelledby="auction-overview">
                <h2 id="auction-overview">Auction Overview</h2>
                <div className="metric-grid">
                    <MetricCard label="Open auctions" value={demo.auctions.open} />
                    <MetricCard label="Awarded auctions" value={demo.auctions.awarded} />
                </div>
            </section>
            <section aria-labelledby="gas-task-overview">
                <h2 id="gas-task-overview">Gas Filling Tasks</h2>
                <div className="metric-grid">
                    <MetricCard label="Pending" value={demo.gasTasks.pending} />
                    <MetricCard label="Active" value={demo.gasTasks.active} />
                    <MetricCard label="Completed today" value={demo.gasTasks.completedToday} />
                </div>
            </section>
            <section aria-labelledby="service-task-overview">
                <h2 id="service-task-overview">Service Tasks</h2>
                <div className="metric-grid">
                    <MetricCard label="Pending" value={demo.serviceTasks.pending} />
                    <MetricCard label="Active" value={demo.serviceTasks.active} />
                    <MetricCard label="Completed today" value={demo.serviceTasks.completedToday} />
                </div>
            </section>
            {/* Vendor and workforce operational overview. */}
            <section aria-labelledby="vendor-overview">
                <h2 id="vendor-overview">Vendors</h2>
                <div className="metric-grid">
                    <MetricCard label="Approved" value={demo.vendors.approved} />
                    <MetricCard label="Pending approval" value={demo.vendors.pending} />
                </div>
            </section>
            <section aria-labelledby="driver-overview">
                <h2 id="driver-overview">Driver Availability</h2>
                <div className="metric-grid">
                    <MetricCard label="Available" value={demo.drivers.available} tone="normal" />
                    <MetricCard label="Busy" value={demo.drivers.busy} />
                    <MetricCard label="Offline" value={demo.drivers.offline} tone="offline" />
                </div>
            </section>
            <section aria-labelledby="technician-overview">
                <h2 id="technician-overview">Technician Availability</h2>
                <div className="metric-grid">
                    <MetricCard label="Available" value={demo.technicians.available} tone="normal" />
                    <MetricCard label="Busy" value={demo.technicians.busy} />
                    <MetricCard label="Offline" value={demo.technicians.offline} tone="offline" />
                </div>
            </section>
            <section aria-labelledby="safety-overview">
                <h2 id="safety-overview">Safety Overview</h2>
                <div className="metric-grid">
                    <MetricCard label="Active safety alarms" value={demo.safety.activeAlarms} tone="critical" />
                </div>
            </section>
        </div>
    );
}
