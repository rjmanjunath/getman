export type ApprovalRole =
  | "VENDOR"
  | "DRIVER"
  | "TECHNICIAN";

export function isApprovalRole(
  role: string
): role is ApprovalRole {
  return (
    role === "VENDOR" ||
    role === "DRIVER" ||
    role === "TECHNICIAN"
  );
}

export function canApproveAccount(
  role: string,
  status: string
): boolean {
  return (
    isApprovalRole(role) &&
    status === "PENDING"
  );
}

export function approvalPath(
  role: ApprovalRole,
  userId: string | number
): string {

  if (!isApprovalRole(role)) {
    throw new Error("Unsupported approval role");
  }

  if (
    typeof userId === "number" &&
    !Number.isSafeInteger(userId)
  ) {
    throw new Error("Invalid account ID");
  }

  const id = String(userId);

  if (
    !/^[1-9][0-9]{0,19}$/.test(id) ||
    (
      id.length === 20 &&
      id > "18446744073709551615"
    )
  ) {
    throw new Error("Invalid account ID");
  }

  return (
    "/api/super-admin/accounts/" +
    role + "/" + id + "/approve"
  );
}

export interface ApprovalResult {
  user_id: string;
  role: ApprovalRole;
  status: "ACTIVE";
}

export function validateApprovalResult(
  value: unknown,
  role: ApprovalRole,
  userId: string | number
): ApprovalResult {

  if (
    typeof value !== "object" ||
    value === null
  ) {
    throw new Error(
      "Unknown approval outcome. Refresh monitoring."
    );
  }

  const result =
    value as Record<string, unknown>;

  if (
    result.user_id !== String(userId) ||
    result.role !== role ||
    result.status !== "ACTIVE"
  ) {
    throw new Error(
      "Unknown approval outcome. Refresh monitoring."
    );
  }

  return {
    user_id: String(userId),
    role,
    status: "ACTIVE",
  };
}
