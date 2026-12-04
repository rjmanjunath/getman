#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
ROOT="$HOME/getman"
DEST="$ROOT/scripts/organization"
OUT=$(mktemp -d "$ROOT/audits/final-script-move.XXXXXXXX")
mkdir -p "$DEST"
python3 -B - "$HOME" "$DEST" "$OUT" <<'PY'
import os,sys,stat,hashlib
from pathlib import Path
home,dest,out=map(Path,sys.argv[1:]); assert dest.resolve()==dest
with (out/'journal.tsv').open('x') as log:
 for n in range(30,37):
  p=home/f'GETMAN_ORG{n}.sh'; q=dest/p.name
  if p.is_symlink() or not p.exists(): continue
  s=p.lstat(); assert stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and s.st_nlink==1
  if q.exists():
   if q.is_symlink() or p.read_bytes()!=q.read_bytes() or stat.S_IMODE(s.st_mode)!=stat.S_IMODE(q.stat().st_mode):
    print('HOLD differing copy:',p.name); continue
  else:
   os.link(p,q)
  # Keep original inode as rollback evidence, even if destination is a separate copy.
  backup=out/p.name; os.link(p,backup)
  log.write(f'PREPARE\t{p}\t{q}\t{backup}\n'); log.flush(); os.fsync(log.fileno())
  try:
   p.unlink(); p.symlink_to(q); assert p.read_bytes()==backup.read_bytes()
  except BaseException:
   if p.is_symlink() and p.resolve()==q: p.unlink()
   if not os.path.lexists(p): os.link(backup,p)
   raise
  log.write(f'VERIFIED\t{p}\t{q}\n'); log.flush(); os.fsync(log.fileno()); print('CENTRALIZED',p.name)
PY
(cd "$OUT" && sha256sum journal.tsv > evidence.sha256)
echo "Report: $OUT"
echo 'Production deployment: HOLD'
