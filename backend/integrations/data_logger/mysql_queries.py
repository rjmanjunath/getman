"""Fixed DATA_LOGGER current-device SELECT queries."""

from sqlalchemy import text

BASE_SELECT = """
SELECT /*+ MAX_EXECUTION_TIME(3000) */
    d.device_id AS device_id,
    d.customer_name AS customer_name,
    d.address AS address,
    d.coordinates AS coordinates,

    t.device_id AS telemetry_id,
    t.gas_level AS gas_level,
    t.gas_detector AS gas_detector,
    t.tank_pressure AS tank_pressure,
    t.line_pressure AS line_pressure,
    t.power_level AS power_level,
    t.meter1 AS meter1,
    t.meter2 AS meter2,
    t.meter3 AS meter3,
    t.meter4 AS meter4,
    t.log_time AS log_time,

    a.device_id AS analog_id,
    a.ang2_lower_limit AS ang2_lower_limit,
    a.ang3_lower_limit AS ang3_lower_limit,
    a.ang5_lower_limit AS ang5_lower_limit,
    a.ang6_lower_limit AS ang6_lower_limit,

    s.device_id AS slave_id,
    s.http_post_interval AS http_post_interval,

    h.device_id AS home_id,
    h.product_model AS product_model,
    h.firmware_version AS firmware_version

FROM data_logger.devicelist AS d

LEFT JOIN data_logger.device_log_current AS t
    ON t.device_id = d.device_id

LEFT JOIN data_logger.analog AS a
    ON a.device_id = d.device_id

LEFT JOIN data_logger.slave_config AS s
    ON s.device_id = d.device_id

LEFT JOIN data_logger.home_config AS h
    ON h.device_id = d.device_id
"""

GET_QUERY = text(
    BASE_SELECT + """
    WHERE d.device_id = :device_id
      AND CAST(d.device_id AS BINARY)
          = CAST(:device_id AS BINARY)
    LIMIT 2
    """
)

FIRST_PAGE_QUERY = text(
    BASE_SELECT + """
    ORDER BY CAST(d.device_id AS BINARY)
    LIMIT :fetch_limit
    """
)

NEXT_PAGE_QUERY = text(
    BASE_SELECT + """
    WHERE CAST(d.device_id AS BINARY)
          > CAST(:after_device_id AS BINARY)
    ORDER BY CAST(d.device_id AS BINARY)
    LIMIT :fetch_limit
    """
)
