#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
ROOT="$HOME/getman"
OUT=$(mktemp -d "$ROOT/audits/final-workspace-review.XXXXXXXX")
python3 -B - "$HOME" "$ROOT" > "$OUT/workspaces.tsv" <<'PY'
import os,sys,stat
from pathlib import Path
home,root=map(Path,sys.argv[1:])
for p in sorted(home.glob('getman-*')):
 if p.is_symlink() or not p.is_dir(): continue
 links=special=foreign=hard=0; size=0; errors=[]; db=False
 for base,dirs,files in os.walk(p,followlinks=False,onerror=lambda e:errors.append(str(e))):
  for name in dirs+files:
   q=Path(base)/name
   try: s=q.lstat()
   except OSError as e: errors.append(str(e)); continue
   if s.st_uid!=os.getuid() or s.st_dev!=p.stat().st_dev: foreign+=1
   if stat.S_ISLNK(s.st_mode): links+=1
   elif stat.S_ISREG(s.st_mode): size+=s.st_size; hard+=s.st_nlink>1
   elif not stat.S_ISDIR(s.st_mode): special+=1
   if name in ('ibdata1','mysql.ibd','node_modules','mysql.sock'): db=True
 print(p.name,size,links,special,foreign,hard,len(errors),'DEPENDENCY' if db else 'REVIEW',sep='\t')
PY
cat "$OUT/workspaces.tsv"
(cd "$OUT" && sha256sum workspaces.tsv > evidence.sha256)
echo "Report: $OUT"
echo 'No workspace moved. Production deployment: HOLD'
