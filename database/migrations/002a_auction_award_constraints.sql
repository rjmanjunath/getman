-- GETMAN V1
-- Migration 002a: Auction award integrity
-- MySQL 8.0 / InnoDB
-- DRAFT ONLY - DO NOT EXECUTE
-- Requires Migration 002.

-- Permit at most one APPROVED award per auction.
-- Historical rejected and revoked awards remain permitted.
-- MySQL UNIQUE indexes allow multiple NULL values.

ALTER TABLE auction_awards
    ADD COLUMN approved_auction_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE
                WHEN status = 'APPROVED' THEN auction_id
                ELSE NULL
            END
        ) STORED,
    ADD UNIQUE KEY uq_approved_auction_award
        (approved_auction_id);
