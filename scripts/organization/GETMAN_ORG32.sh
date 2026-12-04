#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
ROOT="$HOME/getman"
OUT=$(mktemp -d "$ROOT/audits/pointer-dependencies.XXXXXXXX")
python3 -B - "$HOME" "$OUT" <<'PY'
from pathlib import Path
import sys
h,o=map(Path,sys.argv[1:]); rows=[]
for p in sorted(h.glob('GETMAN*CURRENT')):
 if not p.is_file(): continue
 if p.stat().st_size>8192: raise RuntimeError('Oversized pointer '+str(p))
 t=Path(p.read_text().strip()); status='VALID' if t.is_absolute() and t.exists() else 'REVIEW'
 rows.append(f'{status}\t{p}\t{t}\t{t.resolve()}')
(o/'pointers.tsv').write_text('\n'.join(rows)+'\n')
print('Pointers:',len(rows)); print('Review:',sum(r.startswith('REVIEW') for r in rows))
PY
(cd "$OUT" && sha256sum pointers.tsv > evidence.sha256)
printf '%s\n' "$OUT" > "$ROOT/audits/POINTER_DEPENDENCIES_CURRENT"
echo "Report: $OUT"
echo 'No pointers modified. Production deployment: HOLD'
