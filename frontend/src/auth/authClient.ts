export type IdentitySource =
    "LOCAL" | "DATA_LOGGER" | "AUTO";

export type Role =
    "SUPER_ADMIN" |
    "ADMIN" |
    "SUBADMIN" |
    "VENDOR" |
    "DRIVER" |
    "TECHNICIAN" |
    "CUSTOMER";

export interface LoginCredentials {
    source: IdentitySource;
    username: string;
    password: string;
    remember?: boolean;
}

export interface AuthTokens {
    access_token: string;
    refresh_token: string;
    token_type: "bearer";
    expires_in: number;
}

export interface AuthIdentity {
    user_id: number;
    role: Role;
    status: "ACTIVE";
}

const ROLES = new Set<string>([
    "SUPER_ADMIN",
    "ADMIN",
    "SUBADMIN",
    "VENDOR",
    "DRIVER",
    "TECHNICIAN",
    "CUSTOMER"
]);

export class AuthError extends Error {
    constructor(
        public readonly status: number
    ) {
        super(
            status === 401
                ? "Invalid credentials or expired session."
                : status === 429
                ? "Too many attempts. Try again later."
                : "Authentication request failed."
        );
        this.name = "AuthError";
    }
}

async function request(
    path: string,
    method: "GET" | "POST",
    body?: unknown,
    accessToken?: string,
    remembered = false,
    persistent?: boolean
): Promise<unknown> {
    const headers: Record<string, string> = {
        "Accept": "application/json"
    };

    if (remembered) headers["X-Getman-Session"] = "remember-v1";
    if (persistent !== undefined) headers["X-Getman-Persist"] = persistent ? "1" : "0";
    if (body !== undefined) {
        headers["Content-Type"] = "application/json";
    }

    if (accessToken) {
        headers.Authorization = `Bearer ${accessToken}`;
    }

    const response = await fetch(
        `/api/auth/${path}`,
        {
            method,
            headers,
            ...(body === undefined
                ? {}
                : { body: JSON.stringify(body) }),
            cache: "no-store",
            credentials: "same-origin",
            redirect: "error",
            signal: AbortSignal.timeout(15000)
        }
    );

    if (!response.ok) {
        throw new AuthError(response.status);
    }

    return response.json();
}

function parseTokens(value: unknown): AuthTokens {
    if (!value || typeof value !== "object") {
        throw new AuthError(502);
    }

    const data = value as Record<string, unknown>;

    if (
        typeof data.access_token !== "string" ||
        !data.access_token ||
        typeof data.refresh_token !== "string" ||
        (!data.refresh_token && data.remembered !== true) ||
        data.token_type !== "bearer" ||
        typeof data.expires_in !== "number" ||
        !Number.isInteger(data.expires_in) ||
        data.expires_in < 1 ||
        data.expires_in > 900
    ) {
        throw new AuthError(502);
    }

    return {
        access_token: data.access_token,
        refresh_token: data.refresh_token,
        token_type: "bearer",
        expires_in: data.expires_in
    };
}

export async function login(
    credentials: LoginCredentials
): Promise<AuthTokens> {
    const size = new TextEncoder()
        .encode(credentials.password).length;

    const limit = credentials.source === "LOCAL"
        ? 72 : 180;

    if (
        !["LOCAL", "DATA_LOGGER", "AUTO"]
            .includes(credentials.source) ||
        !credentials.username.trim() ||
        credentials.username.length > 100 ||
        size < 1 ||
        size > limit
    ) {
        throw new AuthError(422);
    }

    return parseTokens(
        await request("login", "POST", {
            source: credentials.source,
            username: credentials.username,
            password: credentials.password
        }, undefined, true, credentials.remember === true)
    );
}

export async function getIdentity(
    accessToken: string
): Promise<AuthIdentity> {
    const value = await request(
        "me", "GET", undefined, accessToken
    );

    if (!value || typeof value !== "object") {
        throw new AuthError(502);
    }

    const data = value as Record<string, unknown>;

    if (
        typeof data.user_id !== "number" ||
        !Number.isSafeInteger(data.user_id) ||
        data.user_id < 1 ||
        typeof data.role !== "string" ||
        !ROLES.has(data.role) ||
        data.status !== "ACTIVE"
    ) {
        throw new AuthError(403);
    }

    return {
        user_id: data.user_id,
        role: data.role as Role,
        status: "ACTIVE"
    };
}

export async function refresh(
    refreshToken: string
): Promise<AuthTokens> {
    return parseTokens(
        await request("refresh", "POST", {
            refresh_token: refreshToken
        }, undefined, refreshToken === "")
    );
}

export async function logout(
    accessToken: string
): Promise<void> {
    const result = await request(
        "logout", "POST", undefined, accessToken, true
    );

    if (
        !result ||
        typeof result !== "object" ||
        (result as Record<string, unknown>)
            .status !== "logged_out"
    ) {
        throw new AuthError(502);
    }
}
