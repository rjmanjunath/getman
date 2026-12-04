export type Device = {
  device_id: string;
  customer_name: string | null;
  location: string | null;
  configured: boolean;
  gas_percentage: number | null;
  tank_pressure_bar: number | null;
  line_pressure_bar: number | null;
  detector_percentage: number | null;
  connectivity: string;
  classification: string;
  system_status: string;
  gas_alarm_status: string;
  operation_status: string;
  last_log_time: string | null;
};

function object(value: unknown): Record<string, unknown> {
  if (
    typeof value !== "object" ||
    value === null ||
    Array.isArray(value)
  ) {
    throw new Error("Invalid telemetry object");
  }
  return value as Record<string, unknown>;
}

function text(value: unknown): string {
  if (
    typeof value !== "string" ||
    value.trim().length === 0
  ) {
    throw new Error("Invalid telemetry text");
  }
  return value;
}

function nullableText(value: unknown): string | null {
  if (value === null) return null;
  if (typeof value !== "string") {
    throw new Error("Invalid optional telemetry text");
  }
  return value;
}

function reading(value: unknown): number | null {
  if (value === null) return null;
  if (
    typeof value !== "number" ||
    !Number.isFinite(value)
  ) {
    throw new Error("Invalid telemetry reading");
  }
  return value;
}

export function parseTelemetry(value: unknown): Device[] {
  const response = object(value);

  if (!Array.isArray(response.devices)) {
    throw new Error("Invalid telemetry collection");
  }

  const seen = new Set<string>();

  return response.devices.map((value): Device => {
    const row = object(value);
    const id = text(row.device_id);

    if (seen.has(id)) {
      throw new Error("Duplicate device identifier");
    }
    seen.add(id);

    if (typeof row.configured !== "boolean") {
      throw new Error("Invalid configuration status");
    }

    return {
      device_id: id,
      customer_name: nullableText(row.customer_name),
      location: nullableText(row.location),
      configured: row.configured,
      gas_percentage: reading(row.gas_percentage),
      tank_pressure_bar: reading(row.tank_pressure_bar),
      line_pressure_bar: reading(row.line_pressure_bar),
      detector_percentage: reading(row.detector_percentage),
      connectivity: text(row.connectivity),
      classification: text(row.classification),
      system_status: text(row.system_status),
      gas_alarm_status: text(row.gas_alarm_status),
      operation_status: text(row.operation_status),
      last_log_time: nullableText(row.last_log_time),
    };
  });
}

export function summarizeDevices(rows: readonly Device[]) {
  return {
    total: rows.length,
    configured: rows.filter(r => r.configured).length,
    incomplete: rows.filter(r => !r.configured).length,
    online: rows.filter(r => r.connectivity === "ONLINE").length,
    offline: rows.filter(r => r.connectivity === "OFFLINE").length,
    unknownConnectivity: rows.filter(
      r => !["ONLINE", "OFFLINE"].includes(r.connectivity)
    ).length,
    low: rows.filter(
      r => r.configured && r.classification === "LOW"
    ).length,
    critical: rows.filter(
      r => r.configured && r.classification === "CRITICAL"
    ).length,
  };
}
