import { useState } from "react";
import { signIn } from "../auth/sessionStore";
import type { AuthIdentity } from "../auth/authClient";

type Props = { onAuthenticated: (identity: AuthIdentity) => void };

const REMEMBER_KEY = "getman.remember.v1";

function readRemembered(): {
    username: string;
    source: "LOCAL" | "DATA_LOGGER";
} | null {
    try {
        const raw = localStorage.getItem(REMEMBER_KEY);
        if (!raw) return null;

        const data = JSON.parse(raw);

        if (
            typeof data.username !== "string" ||
            data.username.length > 100 ||
            !["LOCAL", "DATA_LOGGER"].includes(data.source)
        ) {
            return null;
        }

        return {
            username: data.username,
            source: data.source
        };
    } catch {
        return null;
    }
}


export default function LoginPage(
    props: Props
) {
    const [source, setSource] =
        useState<"LOCAL" | "DATA_LOGGER">(readRemembered()?.source ?? "DATA_LOGGER");

    const [username, setUsername] = useState(
        () => readRemembered()?.username ?? ""
    );

    const [remember, setRemember] = useState(
        () => readRemembered() !== null
    );

    const [recovery, setRecovery] = useState(false);
    const [password, setPassword] = useState("");
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");

    async function submit() {
        if (busy) return;

        setBusy(true);
        setError("");

        try {
            const identity = await signIn({
                source,
                username,
                password
            });

            setPassword("");
            try {
                if (remember) {
                    localStorage.setItem(
                        REMEMBER_KEY,
                        JSON.stringify({
                            username,
                            source
                        })
                    );
                } else {
                    localStorage.removeItem(REMEMBER_KEY);
                }
            } catch {
                // Storage failure must not prevent login.
            }

            props.onAuthenticated(identity);

        } catch {
            setPassword("");
            setError("Login failed. Check your credentials or try again later.");

        } finally {
            setBusy(false);
        }
    }

    const [visible, setVisible] = useState(false);
    const [capsLock, setCapsLock] = useState(false);

    return (
        <main className="login-page">
            <section
                className="login-card"
                aria-labelledby="login-title"
            >
                <header className="login-brand">
                    <div className="login-logo"
                         aria-hidden="true">
                        <svg viewBox="0 0 24 24"
                             width="44" height="44"
                             fill="currentColor">
                            <path d="M12 2c1 5-4 7-4 11
                            0 2 1 3 2 3-1-4 4-5 4-9
                            4 3 6 6 6 9a8 8 0 1 1-16 0
                            c0-5 5-9 8-14z"/>
                        </svg>
                    </div>
                    <h1 id="login-title">GETMAN</h1>
                    <p>
                        GAS Energy Tendering,
                        Monitoring And Navigation
                    </p>
                </header>

                <form
                    onSubmit={e => {
                        e.preventDefault();
                        void submit();
                    }}
                >
                    <fieldset className="login-source" disabled={busy}>
                        <legend>Account type</legend>

                        <label>
                            <input
                                type="radio"
                                name="identity-source"
                                checked={source === "DATA_LOGGER"}
                                onChange={() =>
                                    setSource("DATA_LOGGER")}
                            />
                            Super Admin / Admin / Subadmin
                        </label>

                        <label>
                            <input
                                type="radio"
                                name="identity-source"
                                checked={source === "LOCAL"}
                                onChange={() =>
                                    setSource("LOCAL")}
                            />
                            Vendor / Driver / Technician
                        </label>

                        
                    </fieldset>

                    <div className="login-field">
                        <label htmlFor="username">
                            Username
                        </label>
                        <input
                            id="username"
                            name="username"
                            value={username}
                            onChange={e => setUsername(e.target.value)}
                            required
                            maxLength={100}
                            autoComplete="username"
                            placeholder="Enter username"
                            disabled={busy}
                        />
                    </div>

                    <div className="login-field">
                        <label htmlFor="password">
                            Password
                        </label>
                        <div className="login-password">
                            <input
                                id="password"
                                name="password"
                                value={password}
                                onChange={e => setPassword(e.target.value)}
                                required
                                maxLength={180}
                                type={visible
                                    ? "text"
                                    : "password"}
                                autoComplete="current-password"
                                placeholder="Enter password"
                                disabled={busy}
                                onKeyUp={e => setCapsLock(
                                    e.getModifierState(
                                        "CapsLock"
                                    )
                                )}
                                onBlur={() =>
                                    setCapsLock(false)}
                            />
                            <button
                                type="button"
                                aria-pressed={visible}
                                onClick={() =>
                                    setVisible(v => !v)}
                            >
                                {visible ? "Hide" : "Show"}
                            </button>
                        </div>
                    </div>

                    {capsLock && (
                        <p className="login-warning">
                            Caps Lock is ON
                        </p>
                    )}

                    

                    

                    
                    <div className="login-options"
                         style={{
                             display: "flex",
                             alignItems: "center",
                             justifyContent: "space-between",
                             gap: "12px",
                             flexWrap: "wrap"
                         }}>

                        <label style={{
                            display: "inline-flex",
                            alignItems: "center",
                            gap: "7px",
                            cursor: "pointer"
                        }}>
                            <input
                                type="checkbox"
                                checked={remember}
                                disabled={busy}
                                onChange={e => {
                                    const checked = e.target.checked;
                                    setRemember(checked);

                                    if (!checked) {
                                        try {
                                            localStorage.removeItem(
                                                REMEMBER_KEY
                                            );
                                        } catch {
                                            // Storage unavailable.
                                        }
                                    }
                                }}
                                style={{
                                    width: "16px",
                                    height: "16px",
                                    accentColor: "#0ea5e9"
                                }}
                            />
                            Remember Me
                        </label>

                        <button
                            type="button"
                            className="login-link"
                            disabled={busy}
                            aria-expanded={recovery}
                            onClick={() =>
                                setRecovery(v => !v)}
                        >
                            Forgot Password?
                        </button>
                    </div>

                    {recovery && (
                        <div
                            className="login-notice"
                            role="status"
                        >
                            {source === "DATA_LOGGER"
                                ? "Contact your DATA_LOGGER administrator for password recovery."
                                : "Password recovery is not yet available. Contact GETMAN support."}
                        </div>
                    )}

<button
                        type="submit"
                        className="login-submit"
                        disabled={busy}
                    >
                        {busy ? "Signing in..." : "Login"}
                    </button>

                    <p className="login-status"
                       role="status">
                        {error}
                    </p>
                </form>

                <footer className="login-footer">
                    GETMAN • Secure Access
                </footer>
            </section>
        </main>
    );
}
