/**
 * GETMAN V1 - ADMIN Navigation Configuration
 * Menu visibility does not grant backend authorization.
 */
export const adminNavigation = [
    { title: "Overview", items: [
        "Dashboard", "Live Operations Map", "Safety Alarms",
    ] },
    { title: "Device Management", items: [
        "Devices", "Gas Consumption", "Consumption Configuration",
    ] },
    { title: "Operations", items: [
        "Auctions", "Gas Filling Tasks", "Service Tasks",
    ] },
    { title: "Administration", items: [
        "Subadmins", "Vendors", "Drivers", "Technicians",
        "Permissions",
    ] },
    { title: "Finance", items: [
        "Invoices", "Payments", "Vendor Settlements", "Payouts",
    ] },
    { title: "System", items: [
        "Reports", "Audit Logs", "Settings",
    ] },
] as const;
