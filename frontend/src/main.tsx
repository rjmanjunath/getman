/**
 * GETMAN V1 - Application Entry Point
 * Initializes the shared frontend for all supported roles.
 */
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./app/App";

// Load shared GETMAN theme and control styles.
import "./styles/global.css";
import "./styles/controls.css";

// Fail explicitly if the required HTML mount point is missing.
const container = document.getElementById("root");

if (!container) {
    throw new Error("GETMAN application root is missing.");
}

// StrictMode helps identify unsafe React component behavior.
createRoot(container).render(
    <StrictMode>
        <App />
    </StrictMode>
);
