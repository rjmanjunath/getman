-- GETMAN V1
-- Migration 003b: Cross-table auction integrity
-- MySQL 8.0 / InnoDB
-- DRAFT ONLY - DO NOT EXECUTE
-- Requires migrations 002, 002a, 003 and 003a.
-- Review existing data and MySQL compatibility before execution.

-- A winning bid must match the award's auction and vendor.

ALTER TABLE auction_bids
    ADD UNIQUE KEY uq_bid_identity_auction_vendor
        (id, auction_id, vendor_id);

ALTER TABLE auction_awards
    ADD CONSTRAINT fk_award_winning_bid_consistency
        FOREIGN KEY (
            winning_bid_id,
            auction_id,
            winning_vendor_id
        )
        REFERENCES auction_bids (
            id,
            auction_id,
            vendor_id
        );

-- A task must match its referenced award's auction and vendor.

ALTER TABLE auction_awards
    ADD UNIQUE KEY uq_award_identity_auction_vendor
        (id, auction_id, winning_vendor_id);

ALTER TABLE tasks
    ADD CONSTRAINT fk_task_award_consistency
        FOREIGN KEY (
            award_id,
            auction_id,
            vendor_id
        )
        REFERENCES auction_awards (
            id,
            auction_id,
            winning_vendor_id
        );
