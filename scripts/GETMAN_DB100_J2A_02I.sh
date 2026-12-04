#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
python3 -I - <<'PY'
from pathlib import Path
import hashlib,tempfile
h=Path.home(); base=h/'getman-db100-contract-guards.h1s3091j'
files={'contract_guards.candidate.sql':'02d7b7da1c3a9b55da9366f72d2c9f8e2f43422c1887b890ccf2b4fe4866549c','contract_guards.rollback.sql':'045381472be32e090f17105bcd7d37c272d272e0f75f4cdb904e16b47488ac76','isolated_test_plan.txt':'195f619796bffccaf664dc041c618038ed40a16487e4f2604ea7a9e19326936e'}
for n,d in files.items():
 p=base/n
 if p.resolve()!=p or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=d: raise SystemExit('HOLD: '+n)
 print('PASS:',n)
p=base/'contract_guards.candidate.sql'; original=p.read_text()
assert original.endswith('DELIMITER ;\n')
extra='''CREATE TRIGGER db100_task_contract_no_relink BEFORE UPDATE ON tasks
FOR EACH ROW
BEGIN
    IF NOT (OLD.contract_snapshot_id <=> NEW.contract_snapshot_id)
       OR NOT (OLD.auction_id <=> NEW.auction_id)
       OR NOT (OLD.award_id <=> NEW.award_id)
       OR NOT (OLD.vendor_id <=> NEW.vendor_id)
       OR NOT (OLD.task_type <=> NEW.task_type) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Task contract identity cannot change';
    END IF;
END$$
CREATE TRIGGER db100_gfc_no_delete BEFORE DELETE ON gas_filling_contracts
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Filling contract history cannot be deleted';
END$$
'''
out=Path(tempfile.mkdtemp(prefix='getman-db100-contract-guards-v2.',dir=h))
rollback='DROP TRIGGER IF EXISTS db100_gfc_no_delete;\nDROP TRIGGER IF EXISTS db100_task_contract_no_relink;\n'+(base/'contract_guards.rollback.sql').read_text()
plan=(base/'isolated_test_plan.txt').read_text()+ '\nV2 additional tests: reject task contract relink; allow task status update; reject filling contract deletion. Verify all six triggers removed by rollback. Service scope and privileged DDL remain outside these guards.\n'
for n,s in [('contract_guards.v2.candidate.sql',original[:-len('DELIMITER ;\n')]+extra+'DELIMITER ;\n'),('contract_guards.v2.rollback.sql',rollback),('isolated_test_plan.v2.txt',plan)]:
 p=out/n;p.write_text(s);print(n,hashlib.sha256(p.read_bytes()).hexdigest())
print('Candidate workspace:',out)
print('Source integrity: 3/3 PASS; proposed triggers: 6; SQL tests: PENDING')
print('Database connections: NONE; SQL executed: NONE; Production deployment: HOLD; MEDLYNK 2.0: OUTSIDE SCOPE')
PY
