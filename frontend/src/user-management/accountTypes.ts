export type AccountRole =
  | "ADMIN"
  | "SUBADMIN"
  | "VENDOR"
  | "DRIVER"
  | "TECHNICIAN";

export const accountLabels:
  Record<AccountRole, string> = {
    ADMIN: "Admin",
    SUBADMIN: "Subadmin",
    VENDOR: "Vendor",
    DRIVER: "Driver",
    TECHNICIAN: "Technician"
  };

export interface AccountDraft {
  full_name: string;
  username: string;
  email: string;
  mobile: string;
  password: string;
  confirm_password: string;
  business_name: string;
  registration_number: string;
  vendor_id: string;
}

export function emptyDraft(): AccountDraft {
  return {
    full_name: "",
    username: "",
    email: "",
    mobile: "",
    password: "",
    confirm_password: "",
    business_name: "",
    registration_number: "",
    vendor_id: ""
  };
}

export interface VendorOption {
  id: number;
  name: string;
}

export interface AccountRow {
  id: string;
  full_name: string;
  username: string;
  status: string;
  vendor_name?: string;
}

export interface AccountPage {
  items: AccountRow[];
  total: number;
  active: number;
  inactive: number;
}

export interface AccountCreatePayload {
  full_name: string;
  username: string;
  email?: string | undefined;
  mobile?: string | undefined;
  password: string;
  business_name?: string;
  registration_number?: string | undefined;
  vendor_id?: number;
}

export interface AccountManagementApi {
  approve(
    role: AccountRole,
    userId: string | number
  ): Promise<void>;

  create(
    role: AccountRole,
    payload: AccountCreatePayload
  ): Promise<void>;

  list(
    role: AccountRole,
    search: string,
    status: string,
    page: number
  ): Promise<AccountPage>;

  vendors(): Promise<VendorOption[]>;
}

export function requiresVendor(
  role: AccountRole
): boolean {
  return role === "DRIVER"
    || role === "TECHNICIAN";
}

export function buildPayload(
  role: AccountRole,
  draft: AccountDraft
): AccountCreatePayload {

  if (
    !draft.full_name.trim()
    || !draft.username.trim()
    || !draft.password
  ) {
    throw new Error(
      "Name, username and password are required."
    );
  }

  if (
    draft.password !== draft.confirm_password
  ) {
    throw new Error(
      "Passwords do not match."
    );
  }

  const payload: AccountCreatePayload = {
    full_name: draft.full_name.trim(),
    username: draft.username.trim(),
    email: draft.email.trim() || undefined,
    mobile: draft.mobile.trim() || undefined,
    password: draft.password
  };

  if (role === "VENDOR") {

    if (!draft.business_name.trim()) {
      throw new Error(
        "Business name is required."
      );
    }

    payload.business_name =
      draft.business_name.trim();

    payload.registration_number =
      draft.registration_number.trim()
      || undefined;
  }

  if (requiresVendor(role)) {

    const id = Number(draft.vendor_id);

    if (
      !/^[1-9][0-9]*$/.test(draft.vendor_id)
      || !Number.isSafeInteger(id)
    ) {
      throw new Error(
        "Select a valid vendor."
      );
    }

    payload.vendor_id = id;
  }

  return payload;
}
