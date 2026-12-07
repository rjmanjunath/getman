import type {ConsoleRole} from "../navigation/roleNavigation";

export type AccountRole =
  | "SUPER_ADMIN" | "ADMIN" | "SUBADMIN" | "VENDOR" | "DRIVER" | "TECHNICIAN";

export const accountLabels: Record<AccountRole, string> = {
  SUPER_ADMIN: "Super Admin",
  ADMIN: "Admin",
  SUBADMIN: "Subadmin",
  VENDOR: "Vendor",
  DRIVER: "Driver",
  TECHNICIAN: "Service Technician",
};

const creationRoles: Record<ConsoleRole, readonly AccountRole[]> = {
  SUPER_ADMIN: ["SUPER_ADMIN", "ADMIN", "SUBADMIN", "VENDOR", "DRIVER", "TECHNICIAN"],
  ADMIN: ["SUBADMIN", "VENDOR"],
  SUBADMIN: ["VENDOR"],
  VENDOR: ["DRIVER", "TECHNICIAN"],
};

export function canCreateAccount(actor: ConsoleRole, target: AccountRole) {
  return creationRoles[actor].includes(target);
}

type Field = {
  name: string;
  label: string;
  type?: string;
  maxLength?: number;
  required?: boolean;
};

const profileFields: Field[] = [
  {name: "full_name", label: "Full name", maxLength: 200, required: true},
  {name: "date_of_birth", label: "Date of birth", type: "date", required: true},
  {name: "email", label: "Email address", type: "email", maxLength: 255, required: true},
  {name: "phone", label: "Mobile number", type: "tel", maxLength: 30, required: true},
];

const residentialAddress = {name: "residential_address", label: "Residential address", maxLength: 1000};
const staffFields = [
  residentialAddress,
  {name: "designation", label: "Designation", maxLength: 100},
  {name: "department", label: "Department", maxLength: 100},
];

const roleFields: Record<AccountRole, Field[]> = {
  SUPER_ADMIN: [residentialAddress],
  ADMIN: staffFields,
  SUBADMIN: staffFields,
  VENDOR: [
    {name: "business_name", label: "Business name", maxLength: 255, required: true},
    {name: "business_address", label: "Business address", maxLength: 1000, required: true},
    {name: "registration_number", label: "Registration number", maxLength: 100},
    {name: "gst_number", label: "GST number", maxLength: 15},
    {name: "contact_person", label: "Contact person", maxLength: 200},
    {name: "contact_person_mobile", label: "Contact person mobile", type: "tel", maxLength: 30},
  ],
  DRIVER: [
    {name: "licence_number", label: "Licence number", maxLength: 50, required: true},
    {name: "licence_expiry_date", label: "Licence expiry date", type: "date"},
  ],
  TECHNICIAN: [
    residentialAddress,
    {name: "certification_id", label: "Certification ID", maxLength: 100},
  ],
};

export const passwordFields: Field[] = [
  {name: "password", label: "Password", type: "password", required: true},
  {name: "confirm_password", label: "Confirm password", type: "password", required: true},
];

export function createFields(role: AccountRole): Field[] {
  return [
    profileFields[0]!,
    {name: "username", label: "Username", maxLength: 100, required: true},
    {name: "employee_id", label: "Employee ID", maxLength: 64, required: true},
    ...profileFields.slice(1),
    ...roleFields[role],
  ];
}

export function correctionFields(role: AccountRole): Field[] {
  return role === "VENDOR" || requiresVendor(role)
    ? [...profileFields, ...roleFields[role]]
    : [];
}

export type AccountDraft = Record<string, string>;

export interface VendorOption {
  id: number;
  name: string;
}

export interface AccountRow {
  id: string;
  full_name: string;
  username: string;
  status: string;
  can_resubmit: boolean;
  status_management?: {revision: string; actions: StatusAction[]};
}

export interface AccountPage {
  items: AccountRow[];
  total: number;
  active: number;
  inactive: number;
}

export type AccountCreatePayload = Record<string, string | number>;
export type LifecycleAction = "approve" | "reject" | "resubmit";
export type StatusAction = "suspend" | "disable" | "reactivate";

export function isStatusAction(value: unknown): value is StatusAction {
  return value === "suspend" || value === "disable" || value === "reactivate";
}

export interface AccountManagementApi {
  lifecycle(role: AccountRole, userId: string, action: LifecycleAction, payload?: unknown): Promise<void>;
  changeStatus(role: AccountRole, userId: string, action: StatusAction, revision: string, reason?: string): Promise<void>;
  create(role: AccountRole, payload: AccountCreatePayload): Promise<"ACTIVE" | "PENDING">;
  list(role: AccountRole, search: string, status: string, page: number): Promise<AccountPage>;
  vendors(): Promise<VendorOption[]>;
  vendorProfile(userId: string): Promise<Record<string, unknown>>;
}

export function requiresVendor(role: AccountRole): boolean {
  return role === "DRIVER" || role === "TECHNICIAN";
}

export function usernameSuggestion(name: string): string {
  const base = name.normalize("NFKD").replace(/[^\x00-\x7f]/g, "")
    .toLowerCase().replace(/[^a-z0-9]+/g, ".").replace(/^\.|\.$/g, "");
  if (!name.trim()) return "";
  if (base.length < 3) return base ? `user.${base}` : "user";
  return base.slice(0, 100).replace(/\.$/, "");
}

export function buildPayload(role: AccountRole, draft: AccountDraft, selectVendor: boolean): AccountCreatePayload {
  const payload: AccountCreatePayload = {};
  for (const field of createFields(role)) {
    const value = draft[field.name]?.trim() ?? "";
    if (!value && field.required) throw new Error(`${field.label} is required.`);
    if (value) payload[field.name] = value;
  }

  if (!/^[A-Za-z0-9_.@-]{3,100}$/.test(String(payload.username))) {
    throw new Error("Use 3 to 100 letters, numbers, or . _ @ - in the username.");
  }
  if (!/^[A-Za-z0-9_.-]{1,64}$/.test(String(payload.employee_id))) {
    throw new Error("Use letters, numbers, or . _ - in the employee ID.");
  }
  const password = draft.password ?? "";
  if (password !== draft.confirm_password) throw new Error("Passwords do not match.");
  if (Array.from(password).length < 8 || new TextEncoder().encode(password).length > 72 || password.includes("\0")) {
    throw new Error("Use at least 8 characters and at most 72 UTF-8 bytes.");
  }

  payload.password = password;
  payload.confirm_password = password;
  if (selectVendor) {
    const id = Number(draft.vendor_id);
    if (!Number.isSafeInteger(id) || id < 1) throw new Error("Select a valid vendor.");
    payload.vendor_id = id;
  }
  return payload;
}
