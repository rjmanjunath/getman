export type ValidationRole =
    | "SUPER_ADMIN"
    | "ADMIN"
    | "SUBADMIN"
    | "VENDOR"
    | "DRIVER"
    | "TECHNICIAN";

export type ValidationDraft =
    Record<string, string | undefined>;

export type FieldErrors = Record<string, string>;

export function indiaToday(): string {
    const parts = new Intl.DateTimeFormat("en-GB", {
        timeZone: "Asia/Kolkata",
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
    }).formatToParts(new Date());

    const part = (type: string) =>
        parts.find(p => p.type === type)?.value ?? "";

    return `${part("year")}-${part("month")}-${part("day")}`;
}

function validDate(value: string): boolean {
    if (!/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(value)) {
        return false;
    }

    if (value.startsWith("0000-")) return false;

    const date = new Date(value + "T00:00:00Z");

    return Number.isFinite(date.getTime()) &&
        date.toISOString().slice(0, 10) === value;
}

export function validateAccountDraft(
    role: ValidationRole,
    draft: ValidationDraft,
    selectVendor: boolean,
    today: string = indiaToday(),
): FieldErrors {

    const errors: FieldErrors = {};

    const value = (name: string) =>
        (draft[name] ?? "").trim();

    function text(
        name: string,
        label: string,
        maximum: number,
        required = false,
    ) {
        const input = value(name);

        if (required && !input) {
            errors[name] = `${label} is required.`;
        } else if (Array.from(input).length > maximum) {
            errors[name] =
                `${label} must not exceed ${maximum} characters.`;
        } else if (/[\x00-\x1f\x7f]/.test(input)) {
            errors[name] =
                `${label} contains invalid characters.`;
        }

        return input;
    }

    function phone(
        name: string,
        label: string,
        required = false,
    ) {
        const input = text(name, label, 30, required);

        if (input && !/^\+?[0-9]{7,15}$/.test(input)) {
            errors[name] =
                "Enter 7–15 digits, optionally starting with +.";
        }
    }

    text("full_name", "Full name", 200, true);

    const username = text(
        "username", "Username", 100, true,
    );

    if (username &&
        !/^[A-Za-z0-9_.@-]{3,100}$/.test(username)) {
        errors.username =
            "Use 3–100 permitted username characters.";
    }

    const employee = text(
        "employee_id", "Employee ID", 64, true,
    );

    if (employee &&
        !/^[A-Za-z0-9_.-]{1,64}$/.test(employee)) {
        errors.employee_id =
            "Use letters, numbers, underscores, dots or hyphens.";
    }

    const dob = text(
        "date_of_birth", "Date of birth", 10, true,
    );

    if (dob && (!validDate(dob) || dob >= today)) {
        errors.date_of_birth =
            "Enter a valid date of birth earlier than today.";
    }

    phone("phone", "Mobile number", true);

    const email = text(
        "email", "Email address", 255, true,
    );

    if (email && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
        errors.email = "Enter a valid email address.";
    }

    const password = draft.password ?? "";
    const confirmation = draft.confirm_password ?? "";

    if (password.includes("\0")) {
        errors.password =
            "Password contains an invalid character.";
    } else if (Array.from(password).length < 8) {
        errors.password =
            "Password must contain at least 8 characters.";
    } else if (new TextEncoder().encode(password).length > 72) {
        errors.password =
            "Password must not exceed 72 UTF-8 bytes.";
    }

    if (!confirmation) {
        errors.confirm_password = "Confirm your password.";
    } else if (password !== confirmation) {
        errors.confirm_password = "Passwords do not match.";
    }

    if (
        role === "SUPER_ADMIN" ||
        role === "ADMIN" ||
        role === "SUBADMIN" ||
        role === "TECHNICIAN"
    ) {
        text("residential_address", "Residential address", 1000);
    }

    if (role === "ADMIN" || role === "SUBADMIN") {
        text("designation", "Designation", 100);
        text("department", "Department", 100);
    }

    if (role === "VENDOR") {
        text("business_name", "Business name", 255, true);
        text("business_address", "Business address", 1000, true);
        text("registration_number", "Registration number", 100);
        text("contact_person", "Contact person", 200);

        const gst = text("gst_number", "GST number", 15);

        if (gst && !/^[A-Za-z0-9]{15}$/.test(gst)) {
            errors.gst_number =
                "GST number must contain exactly 15 letters or digits.";
        }

        phone("contact_person_mobile", "Contact person mobile");
    }

    if (
        selectVendor &&
        (role === "DRIVER" || role === "TECHNICIAN")
    ) {
        const vendor = value("vendor_id");

        if (
            !/^[1-9][0-9]*$/.test(vendor) ||
            !Number.isSafeInteger(Number(vendor))
        ) {
            errors.vendor_id = "Select an approved vendor.";
        }
    }

    if (role === "DRIVER") {
        text("licence_number", "Licence number", 50, true);

        const expiry = text(
            "licence_expiry_date", "Licence expiry date", 10,
        );

        if (expiry && !validDate(expiry)) {
            errors.licence_expiry_date =
                "Enter a valid licence expiry date.";
        }
    }

    if (role === "TECHNICIAN") {
        text("certification_id", "Certification ID", 100);
    }

    return errors;
}
