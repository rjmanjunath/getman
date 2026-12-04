-- GETMAN V1: Public reference IDs
-- DRAFT ONLY. DO NOT EXECUTE.
-- Internal numeric primary keys remain unchanged.
--
-- Public ID format: TYPE-YYYYMMDD-NNNNNN
-- The suffix uses the existing AUTO_INCREMENT primary key.
-- The date must represent creation date in Asia/Kolkata.
--
-- Rollout:
-- 1. Add nullable columns and unique indexes.
-- 2. Backfill existing records using a verified timezone policy.
-- 3. Update application creation workflows.
-- 4. Verify completeness before enforcing NOT NULL.
--
-- IMPORTANT: This migration is not sufficient by itself to
-- generate public IDs for newly inserted records.

ALTER TABLE vendors
    ADD COLUMN public_id VARCHAR(40) NULL,
    ADD UNIQUE KEY uq_vendors_public_id (public_id);

ALTER TABLE workers
    ADD COLUMN public_id VARCHAR(40) NULL,
    ADD UNIQUE KEY uq_workers_public_id (public_id);

ALTER TABLE auctions
    ADD COLUMN public_id VARCHAR(40) NULL,
    ADD UNIQUE KEY uq_auctions_public_id (public_id);

ALTER TABLE tasks
    ADD COLUMN public_id VARCHAR(40) NULL,
    ADD UNIQUE KEY uq_tasks_public_id (public_id);

-- Future migration after verified backfill:
-- ALTER TABLE vendors MODIFY public_id VARCHAR(40) NOT NULL;
-- ALTER TABLE workers MODIFY public_id VARCHAR(40) NOT NULL;
-- ALTER TABLE auctions MODIFY public_id VARCHAR(40) NOT NULL;
-- ALTER TABLE tasks MODIFY public_id VARCHAR(40) NOT NULL;
