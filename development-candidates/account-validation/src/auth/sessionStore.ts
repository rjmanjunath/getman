import {accountApiError} from "./accountApiErrors";
import {
    login,
    logout,
    refresh,
    getIdentity
} from "./authClient";

import type {
    AuthIdentity,
    AuthTokens,
    LoginCredentials,
    Role
} from "./authClient";

type SessionListener = (
    identity: AuthIdentity | null
) => void;

let tokens: AuthTokens | null = null;
let identity: AuthIdentity | null = null;

let signingIn = false;
let signingOut = false;

let generation = 0;
let expiresAt = 0;

let timer: ReturnType<typeof setTimeout> | null = null;

let renewal: Promise<AuthIdentity> | null = null;
let logoutReplacement: AuthTokens | null = null;

let lease: Promise<void> | null = null;
let releaseLease: (() => void) | null = null;
export async function acquireSessionLease(): Promise<boolean> {
    if (releaseLease) return true;
    if (lease || !navigator.locks) return false;
    return new Promise<boolean>((resolve) => {
        lease = navigator.locks.request("getman-auth-v1", {ifAvailable:true}, async lock => {
            if (!lock) { resolve(false); return; }
            await new Promise<void>(release => { releaseLease = release; resolve(true); });
        }).catch(() => resolve(false)).then(() => { lease = null; releaseLease = null; });
    });
}
async function releaseIdleLease(): Promise<void> {
    if (tokens || signingIn || signingOut || renewal) return;
    const pending = lease;
    releaseLease?.();
    await pending;
}
let restoration: Promise<void> | null = null;
export function restoreRemembered(): Promise<void> {
    if (!restoration) restoration = restoreOnce().finally(() => { restoration = null; });
    return restoration;
}
const logoutFence = "getman-logout-unconfirmed-v1";
async function restoreOnce(): Promise<void> {
    try { if (localStorage.getItem(logoutFence)) return; } catch { return; }
    if (tokens || signingIn || signingOut) return;
    if (!await acquireSessionLease()) return;
    if (tokens || signingIn || signingOut) return;
    signingIn = true;
    const operation = ++generation;
    let candidate: AuthTokens | null = null;
    try {
        const started = Date.now();
        candidate = await refresh("");
        const verified = await getIdentity(candidate.access_token);
        if (operation !== generation || signingOut) throw new Error("Session cancelled");
        installSession(candidate, verified, started + candidate.expires_in * 1000);
    } catch {
        clearSession();
        await revokeBestEffort(candidate);
    } finally { signingIn = false; await releaseIdleLease(); }
}
const listeners = new Set<SessionListener>();

function publish(): void {
    for (const listener of listeners) {
        try {
            listener(currentIdentity());
        } catch {
            // A UI listener must not interrupt session security.
        }
    }
}

function cancelTimer(): void {
    if (timer !== null) {
        clearTimeout(timer);
        timer = null;
    }
}

function clearSession(): void {
    cancelTimer();

    tokens = null;
    identity = null;
    expiresAt = 0;

    publish();
}

function scheduleRenewal(): void {
    cancelTimer();

    if (!tokens || !identity || signingOut) {
        return;
    }

    const remaining = expiresAt - Date.now();

    if (remaining <= 0) {
        generation += 1;
        clearSession();
        void releaseIdleLease();
        return;
    }

    const lead = Math.min(
        60000,
        Math.floor(remaining / 2)
    );

    const delay = Math.max(
        250,
        remaining - lead
    );

    timer = setTimeout(() => {
        timer = null;

        if (!tokens || signingOut) return;

        if (Date.now() >= expiresAt) {
            generation += 1;
            clearSession();
            void releaseIdleLease();
            return;
        }

        void renewSession().catch(() => {
            // Renewal failure clears the session.
        });
    }, delay);
}

function installSession(
    next: AuthTokens,
    verified: AuthIdentity,
    deadline: number
): void {
    if (deadline <= Date.now()) {
        throw new Error("Session expired.");
    }

    tokens = next;
    identity = { ...verified };
    expiresAt = deadline;

    scheduleRenewal();
    publish();
}

async function revokeBestEffort(
    candidate: AuthTokens | null
): Promise<void> {
    if (!candidate) return;

    try {
        await logout(candidate.access_token);
    } catch {
        // Server revocation remains unconfirmed.
    }
}

export function subscribeSession(
    listener: SessionListener
): () => void {
    listeners.add(listener);

    listener(currentIdentity());

    return () => {
        listeners.delete(listener);
    };
}

export async function signIn(
    credentials: LoginCredentials,
    expectedRole?: Role,
    allowedRoles?: readonly Role[]
): Promise<AuthIdentity> {
    if (
        signingIn ||
        signingOut ||
        renewal ||
        tokens
    ) {
        throw new Error(
            "Session operation unavailable."
        );
    }

    if (!navigator.locks) throw new Error("Secure session unavailable in this browser.");
    if (!await acquireSessionLease()) throw new Error("GETMAN is open in another tab.");
    if (signingIn || signingOut || tokens) throw new Error("Session operation unavailable.");
    signingIn = true;

    const operation = ++generation;

    let candidate: AuthTokens | null = null;

    try {
        const started = Date.now();

        candidate = await login(credentials);

        const deadline =
            started + candidate.expires_in * 1000;

        const verified = await getIdentity(
            candidate.access_token
        );

        if (
            credentials.source === "DATA_LOGGER" &&
            !["SUPER_ADMIN", "ADMIN", "SUBADMIN"].includes(
                verified.role
            )
        ) {
            throw new Error(
                "Identity source mismatch."
            );
        }

        if (
            operation !== generation ||
            signingOut
        ) {
            throw new Error(
                "Session operation cancelled."
            );
        }

        // Portal selection cannot grant authority.
        // Only the server-verified identity is accepted.
        if (
            expectedRole !== undefined &&
            verified.role !== expectedRole
        ) {
            throw new Error("Account portal mismatch.");
        }

        if (allowedRoles !== undefined && !allowedRoles.includes(verified.role)) {
            throw new Error("Account portal mismatch.");
        }

        localStorage.removeItem(logoutFence);
        installSession(
            candidate,
            verified,
            deadline
        );

        return { ...verified };

    } catch (error) {
        if (operation === generation) {
            clearSession();
        }

        await revokeBestEffort(candidate);

        throw error;

    } finally {
        signingIn = false;
        await releaseIdleLease();
    }
}

export function renewSession():
    Promise<AuthIdentity> {

    if (tokens && Date.now() >= expiresAt) {
        generation += 1;
        clearSession();
        void releaseIdleLease();

        return Promise.reject(
            new Error("Session expired.")
        );
    }

    if (renewal) return renewal;

    if (
        signingIn ||
        signingOut ||
        !tokens ||
        !identity
    ) {
        return Promise.reject(
            new Error(
                "Session operation unavailable."
            )
        );
    }

    cancelTimer();

    const operation = generation;
    const previousTokens = tokens;
    const previousIdentity = { ...identity };

    renewal = (async () => {
        let candidate: AuthTokens | null = null;

        try {
            const started = Date.now();

            candidate = await refresh(
                previousTokens.refresh_token
            );

            const deadline =
                started + candidate.expires_in * 1000;

            const verified = await getIdentity(
                candidate.access_token
            );

            if (
                verified.user_id !==
                    previousIdentity.user_id ||
                verified.role !==
                    previousIdentity.role
            ) {
                throw new Error("Identity changed.");
            }

            if (
                operation !== generation ||
                signingOut
            ) {
                throw new Error(
                    "Session operation cancelled."
                );
            }

            installSession(
                candidate,
                verified,
                deadline
            );

            return { ...verified };

        } catch (error) {
            if (operation === generation) {
                generation += 1;
                clearSession();
            }

            if (signingOut) {
                logoutReplacement =
                    candidate ?? previousTokens;
            } else {
                await revokeBestEffort(
                    candidate ?? previousTokens
                );
            }

            throw error;

        } finally {
            renewal = null;
            await releaseIdleLease();
        }
    })();

    return renewal;
}

export async function signOut(): Promise<void> {
    if (signingOut) {
        throw new Error(
            "Logout already in progress."
        );
    }

    signingOut = true;
    logoutReplacement = null;

    generation += 1;

    const current = tokens;
    const pending = renewal;

    clearSession();

    try {
        localStorage.setItem(logoutFence, "1");
        if (pending) {
            try {
                await pending;
            } catch {
                // Cancelled renewal cannot restore the session.
            }
        }

        const revocationTarget =
            logoutReplacement ?? current;

        if (revocationTarget) {
            await logout(
                revocationTarget.access_token
            );
            localStorage.removeItem(logoutFence);
        }

    } finally {
        logoutReplacement = null;
        signingOut = false;
        await releaseIdleLease();
    }
}

export function checkSessionExpiry(): void {
    if (tokens && Date.now() >= expiresAt) {
        generation += 1;
        clearSession();
        void releaseIdleLease();
    }
}

export function currentIdentity():
    AuthIdentity | null {

    checkSessionExpiry();

    return identity
        ? { ...identity }
        : null;
}

export function sessionSnapshot():
    AuthIdentity | null {

    if (!tokens || Date.now() >= expiresAt) {
        return null;
    }

    return identity
        ? { ...identity }
        : null;
}

export async function ownVendorProfile():Promise<unknown>{
 checkSessionExpiry();
 if(!tokens||!identity||identity.role!=='VENDOR'||signingOut)throw new Error('Access denied');
 const operation=generation;const controller=new AbortController();const timer=setTimeout(()=>controller.abort(),15000);
 try{const response=await fetch('/api/vendor/me/profile',{headers:{Authorization:'Bearer '+tokens.access_token},cache:'no-store',credentials:'same-origin',redirect:'error',signal:controller.signal});
 if(!response.ok)throw new Error('Profile unavailable');const result:unknown=await response.json();checkSessionExpiry();if(generation!==operation||!tokens||signingOut)throw new Error('Session changed');return result;}finally{clearTimeout(timer);}
}

export async function ownVendorDashboard():Promise<unknown>{
 checkSessionExpiry();
 if(!tokens||!identity||identity.role!=='VENDOR'||signingOut)throw new Error('Access denied');
 const operation=generation;const controller=new AbortController();const timer=setTimeout(()=>controller.abort(),15000);
 try{const response=await fetch('/api/vendor/me/dashboard',{headers:{Authorization:'Bearer '+tokens.access_token},cache:'no-store',credentials:'same-origin',redirect:'error',signal:controller.signal});
 if(!response.ok)throw new Error('Profile unavailable');const result:unknown=await response.json();checkSessionExpiry();if(generation!==operation||!tokens||signingOut)throw new Error('Session changed');return result;}finally{clearTimeout(timer);}
}

export async function monitoringRequest():Promise<unknown>{
 checkSessionExpiry();
 if(!tokens||!identity||!['SUPER_ADMIN','ADMIN','SUBADMIN'].includes(identity.role)||signingOut)throw new Error('Access denied');
 const operation=generation;const controller=new AbortController();const timer=setTimeout(()=>controller.abort(),15000);
 try{const response=await fetch('/api/monitoring/devices',{headers:{Authorization:'Bearer '+tokens.access_token},cache:'no-store',credentials:'same-origin',redirect:'error',signal:controller.signal});
 if(!response.ok)throw new Error('Telemetry unavailable');const result:unknown=await response.json();checkSessionExpiry();if(generation!==operation||!tokens||signingOut)throw new Error('Session changed');return result;}finally{clearTimeout(timer);}
}

export async function accountRequest(
    path: string,
    method: "GET" | "POST",
    body?: unknown
): Promise<unknown> {
    checkSessionExpiry();
    if (!tokens || !identity || signingOut ||
        !["SUPER_ADMIN", "ADMIN", "SUBADMIN", "VENDOR"].includes(identity.role)) {
        throw new Error("Authorization denied");
    }

    const account = /^(SUPER_ADMIN|ADMIN|SUBADMIN|VENDOR|DRIVER|TECHNICIAN)$/;
    const lifecycle = /^(VENDOR|DRIVER|TECHNICIAN)\/[1-9][0-9]{0,19}\/(approve|reject|resubmit)$/;
    const statusChange = /^SUBADMIN\/[1-9][0-9]{0,19}\/status$/.test(path);
    const vendorProfile = /^VENDOR\/[1-9][0-9]{0,19}\/profile$/;
    const valid = method === "GET"
        ? path === "vendor-options" || vendorProfile.test(path) || account.test(path.split("?")[0] ?? "")
        : account.test(path) || lifecycle.test(path) || (statusChange && identity.role === "SUPER_ADMIN");
    if (!valid) throw new Error("Invalid account operation");

    const operation = generation;
    const actor = identity.user_id;
    const role = identity.role;
    const controller = new AbortController();

    const timeout = setTimeout(
        () => controller.abort(),
        15000
    );

    try {
        const response = await fetch(
            "/api/v2/accounts/" + path,
            {
                method,
                headers: {
                    Authorization: "Bearer " + tokens.access_token,
                    "Content-Type": "application/json"
                },
                ...(method === "POST"
                    ? {body: JSON.stringify(body)}
                    : {}),
                cache: "no-store",
                credentials: "same-origin",
                redirect: "error",
                signal: controller.signal
            }
        ).catch(() => {
            throw new Error(method === "POST"
                ? "The outcome could not be confirmed. Refresh accounts before retrying."
                : "Unable to load accounts.");
        });

        checkSessionExpiry();

        if (
            generation !== operation ||
            !tokens ||
            !identity ||
            identity.user_id !== actor ||
            identity.role !== role ||
            signingOut
        ) {
            throw new Error("Session changed");
        }

        if (!response.ok) {
            switch (response.status) {
                case 401:
                case 403:
                    throw new Error(accountApiError(response.status));
                case 409:
                    if (statusChange) {
                        const conflict: unknown = await response.json().catch(() => null);
                        if (conflict && typeof conflict === "object" && "detail" in conflict &&
                            conflict.detail === "Gas-filling task safety cannot be verified for this account") {
                            throw new Error(conflict.detail);
                        }
                        throw new Error("The account status changed or this action is unavailable. Refresh accounts before retrying.");
                    }
                    throw new Error("Username, email, or employee ID already exists, or the account changed");
                case 422:
                    throw new Error(accountApiError(422));
                case 503:
                    throw new Error(accountApiError(503));
                default:
                    throw new Error(accountApiError(response.status));
            }
        }

        const result: unknown = await response.json().catch(() => {
            throw new Error(method === "POST"
                ? "The outcome could not be confirmed. Refresh accounts before retrying."
                : "Unable to load accounts.");
        });

        checkSessionExpiry();

        if (
            generation !== operation ||
            !tokens ||
            !identity ||
            identity.user_id !== actor ||
            identity.role !== role ||
            signingOut
        ) {
            throw new Error("Session changed");
        }

        return result;
    } finally {
        clearTimeout(timeout);
    }
}

export async function historicalMonitoringRequest(
    deviceId: string,
    hours: number
): Promise<unknown> {
    checkSessionExpiry();

    if (
        !tokens ||
        !identity ||
        !["SUPER_ADMIN", "ADMIN", "SUBADMIN"]
            .includes(identity.role) ||
        signingOut
    ) {
        throw new Error("Access denied");
    }

    if (
        !/^DEMO-00[1-5]$/.test(deviceId) ||
        !Number.isInteger(hours) ||
        hours < 1 ||
        hours > 168
    ) {
        throw new Error("Invalid history selection");
    }

    const operation = generation;
    const actor = identity.user_id;

    const params = new URLSearchParams({
        device_id: deviceId,
        hours: String(hours)
    });

    const controller = new AbortController();

    const timer = setTimeout(
        () => controller.abort(),
        15000
    );

    try {
        const response = await fetch(
            "/api/monitoring/history?" + params,
            {
                headers: {
                    Authorization:
                        "Bearer " + tokens.access_token
                },
                cache: "no-store",
                credentials: "same-origin",
                redirect: "error",
                signal: controller.signal
            }
        );

        if (!response.ok) {
            throw new Error("History unavailable");
        }

        const result: unknown = await response.json();

        checkSessionExpiry();

        if (
            generation !== operation ||
            !tokens ||
            !identity ||
            identity.user_id !== actor ||
            signingOut
        ) {
            throw new Error("Session changed");
        }

        return result;

    } finally {
        clearTimeout(timer);
    }
}
