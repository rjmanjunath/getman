-- GETMAN V1
-- Migration 002: Auctions and vendor bids
-- MySQL 8.0 / InnoDB
-- DRAFT ONLY - DO NOT EXECUTE
-- Requires migrations 001 and 001a.

CREATE TABLE device_references (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    external_device_id VARCHAR(150) NOT NULL UNIQUE,
    external_customer_id VARCHAR(150),
    device_name VARCHAR(200),
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
) ENGINE=InnoDB;

CREATE TABLE auctions (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    device_reference_id BIGINT UNSIGNED NOT NULL,
    auction_type ENUM('GAS_FILLING','SERVICE') NOT NULL,
    status ENUM(
        'DRAFT','OPEN','BIDDING_CLOSED',
        'AWARD_PENDING','AWARDED','CANCELLED'
    ) NOT NULL DEFAULT 'DRAFT',

    auction_gas_percentage DECIMAL(5,2),
    estimated_gas_quantity DECIMAL(12,3),

    description TEXT,
    opened_at DATETIME(6),
    bidding_closes_at DATETIME(6),
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),

    FOREIGN KEY (device_reference_id)
        REFERENCES device_references(id),

    CONSTRAINT chk_auction_gas_percentage
        CHECK (
            auction_gas_percentage IS NULL OR
            auction_gas_percentage BETWEEN 0 AND 100
        ),

    CONSTRAINT chk_auction_estimated_quantity
        CHECK (
            estimated_gas_quantity IS NULL OR
            estimated_gas_quantity >= 0
        ),

    INDEX idx_auction_status (auction_type, status),
    INDEX idx_auction_device (device_reference_id)
) ENGINE=InnoDB;

CREATE TABLE auction_bids (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    auction_id BIGINT UNSIGNED NOT NULL,
    vendor_id BIGINT UNSIGNED NOT NULL,

    bid_amount DECIMAL(14,2) NOT NULL,
    currency_code CHAR(3) NOT NULL DEFAULT 'INR',
    pricing_details JSON,

    status ENUM(
        'SUBMITTED','WITHDRAWN','REJECTED','SELECTED'
    ) NOT NULL DEFAULT 'SUBMITTED',

    submitted_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),

    FOREIGN KEY (auction_id) REFERENCES auctions(id),
    FOREIGN KEY (vendor_id) REFERENCES vendors(id),

    CONSTRAINT chk_bid_amount CHECK (bid_amount >= 0),

    INDEX idx_bid_auction (auction_id, status),
    INDEX idx_bid_vendor (vendor_id)
) ENGINE=InnoDB;

CREATE TABLE auction_awards (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    auction_id BIGINT UNSIGNED NOT NULL,
    winning_bid_id BIGINT UNSIGNED NOT NULL,
    winning_vendor_id BIGINT UNSIGNED NOT NULL,

    status ENUM(
        'PENDING_APPROVAL','APPROVED','REJECTED','REVOKED'
    ) NOT NULL DEFAULT 'PENDING_APPROVAL',

    proposed_by_user_id BIGINT UNSIGNED NOT NULL,
    approved_by_user_id BIGINT UNSIGNED,
    approval_reason TEXT,

    proposed_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    decided_at DATETIME(6),

    FOREIGN KEY (auction_id) REFERENCES auctions(id),
    FOREIGN KEY (winning_bid_id) REFERENCES auction_bids(id),
    FOREIGN KEY (winning_vendor_id) REFERENCES vendors(id),
    FOREIGN KEY (proposed_by_user_id) REFERENCES users(id),
    FOREIGN KEY (approved_by_user_id) REFERENCES users(id),

    INDEX idx_award_auction (auction_id, status)
) ENGINE=InnoDB;

CREATE TABLE auction_events (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    auction_id BIGINT UNSIGNED NOT NULL,
    actor_user_id BIGINT UNSIGNED,
    event_type VARCHAR(100) NOT NULL,
    event_details JSON,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),

    FOREIGN KEY (auction_id) REFERENCES auctions(id),
    FOREIGN KEY (actor_user_id) REFERENCES users(id),

    INDEX idx_auction_events (auction_id, created_at)
) ENGINE=InnoDB;
