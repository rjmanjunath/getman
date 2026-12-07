import {accountRequest} from "../auth/sessionStore";
import {isStatusAction} from "./accountTypes";
import type {AccountManagementApi} from "./accountTypes";

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new Error("Invalid account response");
  }
  return value as Record<string, unknown>;
}

function text(value: unknown): string {
  if (typeof value !== "string") throw new Error("Invalid account text");
  return value;
}

function id(value: unknown): string {
  const result = text(value);
  if (!/^[1-9][0-9]{0,19}$/.test(result) ||
      (result.length === 20 && result > "18446744073709551615")) {
    throw new Error("Invalid account identifier");
  }
  return result;
}

function count(value: unknown): number {
  if (typeof value !== "number" || !Number.isSafeInteger(value) || value < 0) {
    throw new Error("Invalid account count");
  }
  return value;
}

export const accountApi: AccountManagementApi = {
  async create(role, payload) {
    const result = object(await accountRequest(role, "POST", payload));
    id(result.user_id);
    if (result.role !== role || (result.status !== "ACTIVE" && result.status !== "PENDING") ||
        result.approval_required !== (result.status === "PENDING") ||
        result.approval_role !== (result.status === "PENDING" ? "ADMIN" : null)) {
      throw new Error("Creation outcome could not be confirmed. Refresh accounts before retrying.");
    }
    return result.status;
  },

  async lifecycle(role, userId, action, payload) {
    const result = object(await accountRequest(`${role}/${id(userId)}/${action}`, "POST", payload));
    const status = {approve: "ACTIVE", reject: "DISABLED", resubmit: "PENDING"}[action];
    if (result.user_id !== userId || result.role !== role || result.status !== status) {
      throw new Error("Account outcome could not be confirmed. Refresh accounts before retrying.");
    }
  },

  async changeStatus(role, userId, action, revision, reason) {
    const result = object(await accountRequest(`${role}/${id(userId)}/status`, "POST", {
      action, expected_revision: id(revision), ...(reason ? {reason} : {}),
    }));
    const status = {suspend: "SUSPENDED", disable: "DISABLED", reactivate: "ACTIVE"}[action];
    if (result.user_id !== userId || result.role !== role || result.status !== status ||
        BigInt(id(result.revision)) !== BigInt(revision) + 1n) {
      throw new Error("Account outcome could not be confirmed. Refresh accounts before retrying.");
    }
  },

  async list(role, search, status, page) {
    const query = new URLSearchParams({search, status, page: String(page)});
    const result = object(await accountRequest(`${role}?${query}`, "GET"));
    if (result.role !== role || !Array.isArray(result.items)) throw new Error("Invalid account list");
    return {
      items: result.items.map(value => {
        const row = object(value);
        const management = row.status_management === undefined ? null : object(row.status_management);
        return {
          id: id(row.id),
          full_name: text(row.full_name),
          username: text(row.username),
          status: text(row.status),
          can_resubmit: row.can_resubmit === true,
          ...(management && Array.isArray(management.actions) ? {
            status_management: {revision: id(management.revision), actions: management.actions.filter(isStatusAction)},
          } : {}),
        };
      }),
      total: count(result.total),
      active: count(result.active),
      inactive: count(result.inactive),
    };
  },

  async vendors() {
    const result = object(await accountRequest("vendor-options", "GET"));
    if (!Array.isArray(result.items) || result.possibly_truncated) {
      throw new Error("Vendor selection unavailable");
    }
    return result.items.map(value => {
      const row = object(value);
      const vendorId = Number(id(row.id));
      if (!Number.isSafeInteger(vendorId)) throw new Error("Unsupported vendor identifier");
      return {id: vendorId, name: text(row.name)};
    });
  },

  async vendorProfile(userId) {
    return object(await accountRequest(`VENDOR/${id(userId)}/profile`, "GET"));
  },
};
