# GETMAN V1 Frontend Architecture

## Proposed technology stack
- React, TypeScript and Vite.
- Tailwind CSS for responsive styling.
- Leaflet for Live Operations Map.
- Recharts for dashboard charts.

## Application structure
- app: Application initialization and routing.
- components: Reusable UI components.
- layouts: Shared and role-specific layouts.
- auth: Authentication and session integration.
- api: Centralized backend API communication.
- types: Shared TypeScript data contracts.
- styles: Branding, theme and responsive styles.
- demo: Synthetic demonstration data only.
- pages: ADMIN, SUBADMIN, VENDOR, DRIVER and TECHNICIAN.

## Coding and security standards
- Comment business logic and security-sensitive code.
- Document component responsibilities and API contracts.
- Backend authorization is authoritative.
- Never embed credentials or private keys in frontend code.
- Never connect the frontend directly to MySQL.
- Clearly distinguish demonstration data from live data.
- Preserve GASMAN and DATA_LOGGER.
- Production deployment remains on HOLD.
