import VendorManagementCandidate from "./VendorManagementCandidate";
import AdminLayout from "../../layouts/AdminLayout";

type Props = {
    role: string;
    busy: boolean;
    onLogout: () => void;
};

export default function AdminHome({
    role,
    busy,
    onLogout,
}: Props) {
    if (role !== "ADMIN") {
        return (
            <main>
                <p role="alert">Access denied.</p>
                <button type="button" disabled={busy} onClick={onLogout}>
                    Sign out
                </button>
            </main>
        );
    }

    return (
        <>
            <div className="getman-session-header">
                <span>Administrator</span>
                <button type="button" disabled={busy} onClick={onLogout}>
                    Sign out
                </button>
            </div>

            <AdminLayout renderPage={page=>page==="Vendors"?<VendorManagementCandidate role={role}/>:null} dashboard={
                <section aria-label="Administration dashboard">
                    <h2>Operations Overview</h2>

                    <p role="status">
                        Live operational metrics are not
                        connected yet.
                    </p>

                    <p>
                        Device, auction, task and financial
                        data will appear after authorized
                        service integration.
                    </p>
                </section>
            } />
        </>
    );
}
