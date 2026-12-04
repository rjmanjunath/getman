import "./GetmanLogin.css";
import { useRef, useState } from "react";
import type { FormEvent } from "react";
import type { Role } from "../auth/authClient";
import { AuthError } from "../auth/authClient";
import { signIn } from "../auth/sessionStore";

const groups: Record<string, readonly Role[]> = {admin:["SUPER_ADMIN","ADMIN","SUBADMIN"],operations:["VENDOR","DRIVER","TECHNICIAN"],customer:["CUSTOMER"]};
export default function RoleLoginPage() {
    const [remember, setRemember] = useState(false);
    const [group, setGroup] = useState("admin");
    const [username, setUsername] = useState("");
    const [password, setPassword] = useState("");
    const [visible, setVisible] = useState(false);
    const [busy, setBusy] = useState(false);
    const [notice, setNotice] = useState("");
    const inFlight = useRef(false);
    async function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (inFlight.current) return;
        setNotice("");
        const bytes = new TextEncoder().encode(password).length;
        if (!username.trim() || bytes < 1 || bytes > 180) {
            setNotice("Enter a valid username and password.");
            return;
        }
        inFlight.current = true;
        setBusy(true);
        setVisible(false);
        try {
            await signIn({ source: "AUTO", username, password, remember }, undefined, groups[group]);
        } catch (error) {
            setNotice(error instanceof AuthError && error.status === 429
                ? "Too many attempts. Try again later."
                : error instanceof AuthError && error.status === 503
                ? "Authentication is temporarily unavailable."
                : "Sign in failed. Check your credentials.");
        } finally {
            setPassword("");
            inFlight.current = false;
            setBusy(false);
        }
    }

    return (
        <main className="login-page gm-login">
            <section className="login-card">
                <header className="login-brand">
                    <div className="gm-flame"><svg viewBox="0 0 40 40" aria-hidden="true"><path d="M20 3C16 13 8 17 8 25a12 12 0 0 0 24 0c0-6-4-11-8-15 1 8-4 10-4 10 2-7 0-17 0-17Z" fill="currentColor"/></svg></div>
                    <h1>GETMAN</h1>
                    <p>Gas Energy Tendering, Monitoring And Navigation</p>
                </header>
                <form onSubmit={submit} aria-busy={busy}>
                    <fieldset disabled={busy}>
                    <fieldset className="gm-groups"><legend>Account type</legend>
                    {Object.entries({admin:"Super Admin / Admin / Subadmin",operations:"Vendor / Driver / Technician",customer:"Customer"}).map(([value,label]) => <label key={value}><input type="radio" name="accountGroup" value={value} checked={group===value} onChange={() => setGroup(value)} />{label}</label>)}
                    </fieldset>
                                <div className="login-field">
                                    <label htmlFor="username">Username</label>
                                    <input id="username" name="username" autoComplete="username" required maxLength={100}
                                        placeholder="Enter your username" value={username} onChange={e => setUsername(e.target.value)} />
                                </div>
                                <div className="login-field">
                                    <label htmlFor="password">Password</label>
                                    <div className="gm-password"><input id="password" name="password" type={visible ? "text" : "password"}
                                        placeholder="Enter your password" autoComplete="current-password" required value={password}
                                        onChange={e => setPassword(e.target.value)} />
                                    <button type="button" aria-controls="password" aria-pressed={visible}
                                        className="gm-eye" aria-label={visible ? "Hide password" : "Show password"} onClick={() => setVisible(v => !v)}><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/>{visible && <path d="M3 3l18 18"/>}</svg></button></div>
                                </div>
                                <label className="gm-remember"><input type="checkbox" checked={remember} onChange={e => setRemember(e.target.checked)} /> Remember Me</label>
                                <button className="login-submit" type="submit" disabled={busy}>{busy ? "Logging in..." : "Login"}</button>
                            </fieldset>
                        </form>
                        {notice && <p className="login-notice" role="alert">{notice}</p>}
            <footer className="gm-form-footer">GETMAN · Secure Access</footer>
            </section>
        </main>
    );
}
