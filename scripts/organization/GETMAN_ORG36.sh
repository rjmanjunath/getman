#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$HOME/getman"
for P in DEVELOPMENT_MOVE_CURRENT POINTER_SYNC_CURRENT; do
 OUT=$(cat "$ROOT/audits/$P"); (cd "$OUT" && sha256sum -c evidence.sha256)
done
python3 -B - "$HOME" <<'PY'
import sys
from pathlib import Path
from collections import Counter
h=Path(sys.argv[1]); r=h/'getman'; c=Counter(); broken=[]
for p in h.iterdir():
 if 'getman' not in p.name.lower() or p==r: continue
 if p.is_symlink():
  c['links']+=1
  if not p.exists(): broken.append(p.name)
 elif p.is_dir(): c['directories']+=1
 elif p.is_file(): c['files']+=1
for k,v in sorted(c.items()): print(k,v)
print('Broken links:',len(broken)); assert not broken, broken
for p in h.glob('GETMAN*CURRENT'):
 if p.is_file():
  assert (r/'development/pointers'/p.name).read_bytes()==p.read_bytes()
  assert Path(p.read_text().strip()).exists()
print('Pointer compatibility: PASS')
print('Centralized development workspaces:',sum(p.is_dir() and not p.is_symlink() for p in (r/'development/workspaces').iterdir()))
PY
for URL in http://127.0.0.1:8100/api/health https://getman.lifemedlink.com/api/health https://getman.lifemedlink.com/; do
 curl -fsS --max-time 15 -o /dev/null -w 'HTTP %{http_code}\n' "$URL"
done
df -h "$ROOT"
echo 'No links removed. Production deployment: HOLD'
