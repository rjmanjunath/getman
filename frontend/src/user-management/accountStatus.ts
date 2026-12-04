import {
  superAdminAccountRequest,
} from "../auth/sessionStore";

import type {
  AccountRole,
} from "./accountTypes";

export type AccountStatusOperation =
  | "SUSPEND"
  | "DISABLE"
  | "REACTIVATE";

export function availableStatusOperations(
  status: string,
): AccountStatusOperation[] {
  switch (status) {
    case "ACTIVE":
      return ["SUSPEND", "DISABLE"];

    case "SUSPENDED":
      return ["REACTIVATE", "DISABLE"];

    case "DISABLED":
      return ["REACTIVATE"];

    default:
      return [];
  }
}

export async function requestAccountStatus(
  role: AccountRole,
  userId: string,
  operation: AccountStatusOperation,
  reason: string,
) {
  if (
    !/^[1-9][0-9]{0,19}$/.test(userId)
  ) {
    throw new Error("Invalid account identifier");
  }

  const normalizedReason = reason.trim();

  if (
    normalizedReason.length === 0 ||
    normalizedReason.length > 1000 ||
    /[\x00-\x1f\x7f]/.test(normalizedReason)
  ) {
    throw new Error("Enter a valid reason");
  }

  return superAdminAccountRequest(
    `${role}/${userId}/status`,
    "POST",
    {
      operation,
      reason: normalizedReason,
    },
  );
}
