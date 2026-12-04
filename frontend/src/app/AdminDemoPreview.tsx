/** GETMAN V1 - Unauthenticated synthetic ADMIN preview. */
import AdminLayout from "../layouts/AdminLayout";
import AdminDashboard from "../pages/admin/AdminDashboard";

type Props = { onExit: () => void };

export default function AdminDemoPreview({ onExit }: Props) {
    return (
        <>
            <div className="demo-toolbar">
                <strong>DEMONSTRATION - No authenticated session</strong>
                <button type="button" className="btn btn-secondary" onClick={onExit}>
                    Return to login
                </button>
            </div>
            <AdminLayout dashboard={<AdminDashboard />} />
        </>
    );
}
