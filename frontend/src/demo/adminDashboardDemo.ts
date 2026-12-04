/**
 * GETMAN V1 - ADMIN Dashboard Demonstration Data
 * Fictional values only. No database or API connections.
 */
export const adminDashboardDemo = {
    source: "SYNTHETIC_DEMO",
    devices: {
        total: 120,
        online: 108,
        offline: 12,
        normal: 84,
        low: 18,
        critical: 6,
    },
    auctions: { open: 8, awarded: 12 },
    gasTasks: { pending: 9, active: 15, completedToday: 24 },
    serviceTasks: { pending: 4, active: 6, completedToday: 8 },
    vendors: { approved: 12, pending: 3 },
    drivers: { available: 20, busy: 15, offline: 5 },
    technicians: { available: 8, busy: 6, offline: 2 },
    safety: { activeAlarms: 3 },
} as const;
