/** GETMAN V1 - ADMIN Layout (synthetic preview only). */
import { useState } from "react";
import type { ReactNode } from "react";
import AdminSidebar from "../components/AdminSidebar";
import "../styles/sidebar.css";
import "../styles/admin-layout.css";

type Props = { dashboard: ReactNode; renderPage?: (page:string)=>ReactNode };

export default function AdminLayout({ dashboard, renderPage }: Props) {
    // Local navigation state does not grant account permissions.
    const [collapsed, setCollapsed] = useState(false);
    const [activePage, setActivePage] = useState("Dashboard");

    return (
        <div className="admin-layout">
            <AdminSidebar collapsed={collapsed} activePage={activePage}
                onToggle={() => setCollapsed(value => !value)}
                onSelect={setActivePage} />
            <main className="admin-content">
                <header className="admin-header">
                    <h1>{activePage}</h1>
                    <p>GETMAN Administration</p>
                </header>
                {activePage === "Dashboard" ? dashboard :
                    (renderPage?.(activePage) ?? <p>This module is under development.</p>)}
            </main>
        </div>
    );
}
