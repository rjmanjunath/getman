import {
    isApprovalRole,
    approvalPath,
    validateApprovalResult
} from "./accountApproval";

import {superAdminAccountRequest}
    from "../auth/sessionStore";

import type {
    AccountManagementApi,
    AccountPage,
    AccountRow,
    VendorOption
} from "./accountTypes";

function object(value: unknown): Record<string, unknown> {
    if (
        !value ||
        typeof value !== "object" ||
        Array.isArray(value)
    ) {
        throw new Error("Invalid account response");
    }

    return value as Record<string, unknown>;
}

function text(value: unknown): string {
    if (typeof value !== "string") {
        throw new Error("Invalid account text");
    }
    return value;
}

function count(value: unknown): number {
    if (
        typeof value !== "number" ||
        !Number.isSafeInteger(value) ||
        value < 0
    ) {
        throw new Error("Invalid account count");
    }

    return value;
}

function id(value: unknown): number {
    if (
        typeof value !== "string" ||
        !/^[1-9][0-9]*$/.test(value)
    ) {
        throw new Error("Invalid account ID");
    }

    const result = Number(value);

    if (!Number.isSafeInteger(result)) {
        throw new Error("Unsupported account ID");
    }

    return result;
}

function exactAccountId(value: unknown): string {
    if (
        typeof value !== "string" ||
        !/^[1-9][0-9]{0,19}$/.test(value) ||
        (
            value.length === 20 &&
            value > "18446744073709551615"
        )
    ) {
        throw new Error("Invalid account ID");
    }

    return value;
}

export const accountApi: AccountManagementApi = {

    async approve(role, userId) {

        if (!isApprovalRole(role)) {
            throw new Error("Unsupported approval role");
        }

        const prefix = "/api/super-admin/accounts/";

        const path = approvalPath(role, userId);

        if (!path.startsWith(prefix)) {
            throw new Error("Invalid approval endpoint");
        }

        const result = await superAdminAccountRequest(
            path.slice(prefix.length),
            "POST"
        );

        validateApprovalResult(
            result,
            role,
            userId
        );
    },

    async create(role, payload) {

        if (!/^[A-Za-z0-9_.@-]{3,100}$/.test(payload.username)) {
            throw new Error("Invalid username");
        }

        if (
            !payload.email ||
            payload.email.length > 255 ||
            !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(payload.email)
        ) {
            throw new Error("Valid email is required");
        }

        if (
            !payload.full_name.trim() ||
            payload.full_name.length > 200
        ) {
            throw new Error("Invalid full name");
        }

        if (
            Array.from(payload.password).length < 12 ||
            new TextEncoder().encode(payload.password).length > 72 ||
            !payload.password.trim() ||
            payload.password.includes("\u0000")
        ) {
            throw new Error("Password must satisfy security requirements");
        }

        if (
            payload.mobile &&
            !/^\+?[0-9]{7,15}$/.test(payload.mobile)
        ) {
            throw new Error("Invalid mobile number");
        }

        const {mobile, ...rest} = payload;

        const result = object(
            await superAdminAccountRequest(
                role,
                "POST",
                {
                    ...rest,
                    confirm_password: payload.password,
                    ...(mobile ? {phone: mobile} : {})
                }
            )
        );

        exactAccountId(result.user_id);

        if (result.role !== role) {
            throw new Error("Account result mismatch");
        }
    },

    async list(role, search, status, page): Promise<AccountPage> {
        const params = new URLSearchParams({
            search,
            status,
            page: String(page)
        });

        const result = object(
            await superAdminAccountRequest(
                role + "?" + params.toString(),
                "GET"
            )
        );

        if (
            result.role !== role ||
            !Array.isArray(result.items)
        ) {
            throw new Error("Invalid account list");
        }

        const items: AccountRow[] = result.items.map(value => {
            const row = object(value);

            return {
                id: exactAccountId(row.id),
                full_name: text(row.full_name),
                username: text(row.username),
                status: text(row.status),
                ...(typeof row.vendor_name === "string"
                    ? {vendor_name: row.vendor_name}
                    : {})
            };
        });

        return {
            items,
            total: count(result.total),
            active: count(result.active),
            inactive: count(result.inactive)
        };
    },

    async vendors(): Promise<VendorOption[]> {
        const result = object(
            await superAdminAccountRequest(
                "vendor-options",
                "GET"
            )
        );

        if (
            !Array.isArray(result.items) ||
            result.possibly_truncated === true
        ) {
            throw new Error("Vendor selection unavailable");
        }

        return result.items.map(value => {
            const row = object(value);

            return {
                id: id(row.id),
                name: text(row.name)
            };
        });
    }
};
