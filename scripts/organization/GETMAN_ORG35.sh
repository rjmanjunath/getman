#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
ROOT="$HOME/getman"
OUT=$(mktemp -d "$ROOT/audits/pointer-sync.XXXXXXXX")
python3 -B - "$HOME" "$OUT" <<'PY'
import sys,os,tempfile,hashlib
from pathlib import Path
h,o=map(Path,sys.argv[1:]); d=h/'getman/development/pointers'; d.mkdir(exist_ok=True)
assert d.resolve()==d
rows=[]; pending=[]
for p in sorted(h.glob('GETMAN*CURRENT')):
 if not p.is_file(): continue
 assert not p.is_symlink() and p.stat().st_size<=8192
 data=p.read_bytes(); t=Path(data.decode().strip()); assert t.is_absolute() and t.exists()
 q=d/p.name
 if os.path.lexists(q): assert q.is_file() and not q.is_symlink() and q.stat().st_nlink==1
 pending.append((p,q,data))
for p,q,data in pending:
 assert p.read_bytes()==data
 if not q.exists() or q.read_bytes()!=data:
  if q.exists(): (o/(q.name+'.previous')).write_bytes(q.read_bytes())
  fd,tmp=tempfile.mkstemp(dir=d)
  with os.fdopen(fd,'wb') as f: f.write(data); f.flush(); os.fsync(f.fileno())
  os.replace(tmp,q)
 assert p.read_bytes()==q.read_bytes()==data
 rows.append(f'{p.name}\t{hashlib.sha256(data).hexdigest()}')
(o/'pointers.tsv').write_text('\n'.join(rows)+'\n')
print('Pointer copies verified:',len(rows)); print('HOME authoritative pointers unchanged')
PY
(cd "$OUT" && sha256sum pointers.tsv > evidence.sha256 && sha256sum -c evidence.sha256)
printf '%s\n' "$OUT" > "$ROOT/audits/POINTER_SYNC_CURRENT"
echo 'Production deployment: HOLD'
