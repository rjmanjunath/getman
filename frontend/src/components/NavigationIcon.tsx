/** GETMAN V1 - Lightweight navigation icons. */
const paths: Readonly<Record<string, string>> = {
    Dashboard: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    "Live Operations Map": "M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3z M9 3v15 M15 6v15",
    "Safety Alarms": "M12 3L2 21h20z M12 9v5 M12 17v1",
    Devices: "M5 5h14v14H5z M9 9h6v6H9z M9 2v3 M15 2v3 M9 19v3 M15 19v3",
    "Gas Consumption": "M3 3v18h18 M7 15l5-6 4 3 5-7",
    "Consumption Configuration": "M4 6h16 M4 12h16 M4 18h16 M8 3v6 M16 9v6 M10 15v6",
    Auctions: "M5 4l4-2 8 8-4 4z M11 12l9 9 M3 21h10",
    "Gas Filling Tasks": "M3 5h12v13H3z M15 10h4l3 4v4h-7 M6 18v3 M18 18v3",
    "Service Tasks": "M14 6l4-4 4 4-4 4-4-1L5 21l-3-3 11-10z",
    Subadmins: "M8 11a4 4 0 1 0 0-8a4 4 0 0 0 0 8 M2 21v-3a6 6 0 0 1 12 0v3 M18 8v8 M14 12h8",
    Vendors: "M3 21V7h10v14 M13 11h8v10 M1 21h22 M6 10h4 M6 14h4 M6 18h4 M16 15h2",
    Drivers: "M12 2a10 10 0 1 0 0 20a10 10 0 1 0 0-20 M3 9h18 M12 9v12 M4 16l8-7 8 7",
    Technicians: "M4 21v-7h16v7z M8 14v-4h8v4 M2 17h20 M10 4h4 M12 2v4",
    Permissions: "M12 2l9 4v7c0 5-9 9-9 9S3 18 3 13V6z M8 12l3 3 5-6",
    Invoices: "M5 2h10l4 4v16l-4-2-3 2-3-2-4 2z M8 9h8 M8 13h8 M8 17h5",
    Payments: "M2 5h20v14H2z M2 9h20 M5 15h5",
    "Vendor Settlements": "M3 7h17 M16 3l4 4-4 4 M21 17H4 M8 13l-4 4 4 4",
    Payouts: "M3 6h18v14H3z M15 11h6v5h-6z M3 6l14-4v4",
    Reports: "M4 3v18h17 M8 17v-5 M13 17V8 M18 17V4",
    "Audit Logs": "M6 3h12v19H6z M9 7h6 M9 11h6 M9 15h6 M9 19h3",
    Settings: "M12 3v3 M12 18v3 M3 12h3 M18 12h3 M5 5l3 3 M16 16l3 3 M5 19l3-3 M16 8l3-3 M12 6a6 6 0 1 0 0 12a6 6 0 1 0 0-12",
};

/** Decorative icon; the visible menu label remains accessible. */
export default function NavigationIcon({ page }: { page: string }) {
    return (
        <svg viewBox="0 0 24 24" width="18" height="18"
            fill="none" stroke="currentColor" strokeWidth="1.8"
            strokeLinecap="round" strokeLinejoin="round"
            aria-hidden="true" focusable="false">
            <path d={paths[page] ?? "M4 4h16v16H4z M8 12h8"} />
        </svg>
    );
}
