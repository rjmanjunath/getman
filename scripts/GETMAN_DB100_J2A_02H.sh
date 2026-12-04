#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
python3 -I - <<'PY'
from pathlib import Path
import hashlib,tempfile
home=Path.home()
base=home/'getman-db100-contract-writer.4l_zjobo'
expected={'contract_repository.py':'9e792b2b204c8b6e58800b44d5fd7f340247ba4eac8a422bf2df303bcd5815ec','contract_writer.py':'49edf7fc4d58fd600d93e9fcca1568a9dfbbbce637519a81355f587104736c95','test_contract_writer.py':'b9a5fe205664e46f2a9bf76c0c8b5b4064498985001108824496076fcb9fdb3e','transaction_v2.py':'376b1dcec4443c72187b5fceb255b1ef7d219f8d085740263872fe371ae87250','validator.py':'62a0eceac3a8d543c96ee988ebbc535f71cabacd8ded79c30994403cccaa46e5'}
for name,digest in expected.items():
    p=base/name
    if p.resolve()!=p or p.is_symlink() or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=digest: raise SystemExit('HOLD: source integrity '+name)
    print('PASS:',name)
source=home/'getman-db100-execution01/execution_candidate.sql'
if source.resolve()!=source or not source.is_file() or hashlib.sha256(source.read_bytes()).hexdigest()!='5cde892ba0c29840a0d80fd0e448bcf324d79403544134ebf967a94be4fee132': raise SystemExit('HOLD: schema source integrity')
print('PASS: frozen execution schema')
out=Path(tempfile.mkdtemp(prefix='getman-db100-contract-guards.',dir=home))
sql='''-- ISOLATED CANDIDATE ONLY. NOT AUTHORIZED FOR PRODUCTION.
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
'''
rollback='-- ISOLATED CANDIDATE ONLY. Never run against production.\n'+''.join('DROP TRIGGER IF EXISTS '+n+';\n' for n in ('db100_gfc_terms_no_update','db100_gfc_match_insert','db100_acs_no_delete','db100_acs_no_update'))
plan='''Pending actual isolated MySQL tests:
1. Reject snapshot UPDATE.
2. Reject snapshot DELETE.
3. Accept matching percentage contract.
4. Reject mismatched percentage contract.
5. Accept matching quantity contract.
6. Reject mismatched quantity contract.
7. Reject filling terms UPDATE.
8. Allow legitimate filling status transition.
9. Verify rollback removes only candidate triggers in disposable schema.
Limitations: trigger DDL implicitly commits; apply only in disposable isolated schema. No protection from privileged DDL, TRUNCATE, or alternate task snapshot linkage; task linkage, service scope, source authority and lock ordering require further review. No SQL execution performed.
'''
for name,data in [('contract_guards.candidate.sql',sql),('contract_guards.rollback.sql',rollback),('isolated_test_plan.txt',plan)]:
    p=out/name;p.write_text(data);print(name,hashlib.sha256(p.read_bytes()).hexdigest())
print('Candidate workspace:',out)
print('Source integrity: 6/6 PASS; proposed triggers: 4; SQL tests: PENDING')
print('Database connections: NONE; SQL executed: NONE; Production deployment: HOLD; MEDLYNK 2.0: OUTSIDE SCOPE')
PY
