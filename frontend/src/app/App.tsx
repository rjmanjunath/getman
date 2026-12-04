import UnifiedConsole from "../pages/UnifiedConsole";
import {isConsoleRole} from "../navigation/roleNavigation";
import { useEffect, useState } from "react";
import RoleLoginPage from "../pages/RoleLoginPage";
import "../styles/role-login.css";


import {
    signOut,
    sessionSnapshot,
    checkSessionExpiry,
    subscribeSession, restoreRemembered
} from "../auth/sessionStore";
import type { AuthIdentity } from "../auth/authClient";
import "../styles/login.css";

export default function App() {
    const [identity, setIdentity] =
        useState<AuthIdentity | null>(
            sessionSnapshot
        );

    const [restoring, setRestoring] = useState(true);
    const [busy, setBusy] = useState(false);
    const [notice, setNotice] = useState("");

    useEffect(() => {
        const roleLabels: Record<string, string> = {
            SUPER_ADMIN: "Super Admin",
            ADMIN: "Admin",
            SUBADMIN: "Subadmin",
            VENDOR: "Vendor",
            DRIVER: "Driver",
            TECHNICIAN: "Technician",
            CUSTOMER: "Customer"
        };

        const label = identity?.status === "ACTIVE"
            ? roleLabels[identity.role]
            : undefined;

        document.title = label
            ? `GETMAN V1 | ${label}`
            : "GETMAN V1";

        return () => {
            document.title = "GETMAN V1";
        };
    }, [identity?.role, identity?.status]);


    useEffect(() => {
        const unsubscribe =
            subscribeSession(setIdentity);

        const check = () => {
            checkSessionExpiry();
        };

        window.addEventListener("focus", check);
        window.addEventListener("pageshow", check);

        document.addEventListener(
            "visibilitychange",
            check
        );

        check();

        return () => {
            unsubscribe();

            window.removeEventListener(
                "focus", check
            );

            window.removeEventListener(
                "pageshow", check
            );

            document.removeEventListener(
                "visibilitychange", check
            );
        };
    }, []);

    useEffect(() => { void restoreRemembered().finally(() => setRestoring(false)); }, []);

    async function exit() {
        if (busy) return;

        setBusy(true);
        setNotice("");

        try {
            await signOut();
        } catch {
            setNotice(
                "Local session cleared. Server logout could not be confirmed."
            );
        } finally {
            setIdentity(null);
            setBusy(false);
        }
    }

    if (restoring) return <main role="status">Checking session…</main>;
    if (!identity) {
        return (
            <>
                {notice && <p role="alert">{notice}</p>}
                <RoleLoginPage />
            </>
        );
    }

    if (identity.status === "ACTIVE" && isConsoleRole(identity.role)) {
        return <UnifiedConsole key={String(identity.user_id)+":"+identity.role} role={identity.role} busy={busy} onLogout={()=>void exit()}/>;
    }

    return (
        <main className="login-page">
            <section className="login-card">
                <header className="login-brand">
                    <h1>GETMAN</h1>
                    <p>Verified account</p>
                </header>

                <p>Role: {identity.role === "SUPER_ADMIN" ? "Super Administrator" : identity.role}</p>
                <p>Account status: {identity.status}</p>

                <p role="status">
                    Dashboard integration pending.
                </p>

                <button
                    type="button"
                    className="login-submit"
                    disabled={busy}
                    onClick={() => void exit()}
                >
                    {busy ? "Signing out..." : "Logout"}
                </button>
            </section>
        </main>
    );
}
