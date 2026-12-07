CREATE TABLE user_profiles (
    user_id BIGINT UNSIGNED NOT NULL,

    organization_vendor_id BIGINT UNSIGNED NULL,

    organization_scope BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            COALESCE(organization_vendor_id, 0)
        ) STORED,

    employee_id VARCHAR(64)
        CHARACTER SET ascii
        COLLATE ascii_general_ci NULL,

    date_of_birth DATE NULL,
    residential_address VARCHAR(1000) NULL,
    designation VARCHAR(100) NULL,
    department VARCHAR(100) NULL,

    created_at DATETIME(6) NOT NULL
        DEFAULT CURRENT_TIMESTAMP(6),

    updated_at DATETIME(6) NOT NULL
        DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),

    PRIMARY KEY (user_id),

    CONSTRAINT uq_up_org_employee
        UNIQUE (organization_scope, employee_id),

    INDEX idx_up_vendor (organization_vendor_id),

    CONSTRAINT fk_up_user
        FOREIGN KEY (user_id)
        REFERENCES users(id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_up_vendor
        FOREIGN KEY (organization_vendor_id)
        REFERENCES vendors(id)
        ON DELETE RESTRICT,

    CONSTRAINT chk_up_vendor
        CHECK (
            organization_vendor_id IS NULL
            OR organization_vendor_id > 0
        ),

    CONSTRAINT chk_up_employee
        CHECK (
            employee_id IS NULL
            OR (
                CHAR_LENGTH(employee_id) BETWEEN 1 AND 64
                AND employee_id = TRIM(employee_id)
                AND CHAR_LENGTH(TRIM(employee_id)) > 0
            )
        )
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_0900_ai_ci;


CREATE TABLE vendor_profiles (
    vendor_id BIGINT UNSIGNED NOT NULL,

    gstin CHAR(15)
        CHARACTER SET ascii
        COLLATE ascii_general_ci NULL,

    business_address VARCHAR(1000) NULL,

    latitude DECIMAL(9,6) NULL,
    longitude DECIMAL(10,6) NULL,

    contact_person VARCHAR(200) NULL,

    created_at DATETIME(6) NOT NULL
        DEFAULT CURRENT_TIMESTAMP(6),

    updated_at DATETIME(6) NOT NULL
        DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),

    PRIMARY KEY (vendor_id),

    CONSTRAINT fk_vp_vendor
        FOREIGN KEY (vendor_id)
        REFERENCES vendors(id)
        ON DELETE RESTRICT,

    CONSTRAINT chk_vp_coordinates
        CHECK (
            (latitude IS NULL AND longitude IS NULL)
            OR (
                latitude IS NOT NULL
                AND longitude IS NOT NULL
                AND latitude BETWEEN -90 AND 90
                AND longitude BETWEEN -180 AND 180
            )
        ),

    CONSTRAINT chk_vp_gstin_length
        CHECK (
            gstin IS NULL
            OR CHAR_LENGTH(gstin) = 15
        )
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_0900_ai_ci;


CREATE TABLE driver_licences (
    worker_id BIGINT UNSIGNED NOT NULL,

    licence_number VARCHAR(50) NULL,

    issue_date DATE NULL,
    expiry_date DATE NULL,

    vehicle_classes JSON NULL,

    created_at DATETIME(6) NOT NULL
        DEFAULT CURRENT_TIMESTAMP(6),

    updated_at DATETIME(6) NOT NULL
        DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),

    PRIMARY KEY (worker_id),

    CONSTRAINT fk_dl_worker
        FOREIGN KEY (worker_id)
        REFERENCES workers(id)
        ON DELETE RESTRICT,

    CONSTRAINT chk_dl_dates
        CHECK (
            issue_date IS NULL
            OR expiry_date IS NULL
            OR expiry_date >= issue_date
        ),

    CONSTRAINT chk_dl_classes
        CHECK (
            vehicle_classes IS NULL
            OR JSON_TYPE(vehicle_classes) = 'ARRAY'
        )
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_0900_ai_ci;
