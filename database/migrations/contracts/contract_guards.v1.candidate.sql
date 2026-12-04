-- ISOLATED CANDIDATE ONLY. NOT AUTHORIZED FOR PRODUCTION.
DELIMITER $$
CREATE TRIGGER db100_acs_no_update BEFORE UPDATE ON auction_contract_snapshots
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Frozen contract cannot be updated';
END$$
CREATE TRIGGER db100_acs_no_delete BEFORE DELETE ON auction_contract_snapshots
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Frozen contract cannot be deleted';
END$$
CREATE TRIGGER db100_gfc_match_insert BEFORE INSERT ON gas_filling_contracts
FOR EACH ROW
BEGIN
    IF NOT EXISTS (SELECT 1 FROM tasks t JOIN auction_contract_snapshots s ON s.id=t.contract_snapshot_id
      WHERE t.id=NEW.task_id AND s.vendor_id=NEW.vendor_id AND s.task_type='GAS_FILLING'
      AND s.completion_basis=NEW.completion_basis AND (s.target_percentage <=> NEW.target_percentage)
      AND (s.contracted_quantity_kg <=> NEW.contracted_quantity_kg)) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Filling terms differ from frozen contract';
    END IF;
END$$
CREATE TRIGGER db100_gfc_terms_no_update BEFORE UPDATE ON gas_filling_contracts
FOR EACH ROW
BEGIN
    IF NOT (OLD.task_id <=> NEW.task_id) OR NOT (OLD.vendor_id <=> NEW.vendor_id)
      OR NOT (OLD.task_type <=> NEW.task_type) OR NOT (OLD.completion_basis <=> NEW.completion_basis)
      OR NOT (OLD.target_percentage <=> NEW.target_percentage)
      OR NOT (OLD.contracted_quantity_kg <=> NEW.contracted_quantity_kg) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Frozen filling terms cannot change';
    END IF;
END$$
DELIMITER ;
