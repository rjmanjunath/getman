export type HistorySample = {
    recorded_at: string;
    gas_level_percent: number;
    tank_pressure_bar: number;
    line_pressure_bar: number;
    gas_detector_raw: number;
    power_level: number;
};

export type HistoryResult = {
    device_id: string;
    source: "LOCAL_SIMULATION";
    timezone: "UTC";
    hours: number;
    count: number;
    truncated: boolean;
    samples: HistorySample[];
};

function object(value: unknown): Record<string, unknown> {
    if (
        typeof value !== "object" ||
        value === null ||
        Array.isArray(value)
    ) {
        throw new Error("Invalid history object");
    }

    return value as Record<string, unknown>;
}

function number(
    value: unknown,
    min: number,
    max: number
): number {
    if (
        typeof value !== "number" ||
        !Number.isFinite(value) ||
        value < min ||
        value > max
    ) {
        throw new Error("Invalid historical reading");
    }

    return value;
}

export function parseHistory(
    value: unknown,
    deviceId: string,
    hours: number
): HistoryResult {
    const data = object(value);

    if (
        data.device_id !== deviceId ||
        data.source !== "LOCAL_SIMULATION" ||
        data.timezone !== "UTC" ||
        data.hours !== hours ||
        typeof data.truncated !== "boolean" ||
        !Array.isArray(data.samples) ||
        data.samples.length > 10080 ||
        data.count !== data.samples.length
    ) {
        throw new Error("Invalid history response");
    }

    let previous = -Infinity;

    const samples = data.samples.map(
        (value): HistorySample => {
            const row = object(value);

            if (
                typeof row.recorded_at !== "string" ||
                !/(Z|\+00:00)$/.test(row.recorded_at)
            ) {
                throw new Error("Invalid timestamp");
            }

            const timestamp = Date.parse(
                row.recorded_at
            );

            if (
                !Number.isFinite(timestamp) ||
                timestamp <= previous
            ) {
                throw new Error("Invalid sample order");
            }

            previous = timestamp;

            return {
                recorded_at: row.recorded_at,

                gas_level_percent: number(
                    row.gas_level_percent, 0, 100
                ),

                tank_pressure_bar: number(
                    row.tank_pressure_bar, 0, 20
                ),

                line_pressure_bar: number(
                    row.line_pressure_bar, 0, 2
                ),

                gas_detector_raw: number(
                    row.gas_detector_raw, 4, 20
                ),

                power_level: number(
                    row.power_level, 0, 100
                )
            };
        }
    );

    return {
        device_id: deviceId,
        source: "LOCAL_SIMULATION",
        timezone: "UTC",
        hours,
        count: samples.length,
        truncated: data.truncated,
        samples
    };
}
