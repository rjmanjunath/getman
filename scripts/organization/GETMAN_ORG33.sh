#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
ROOT="$HOME/getman"
OUT=$(mktemp -d "$ROOT/audits/link-review.XXXXXXXX")
python3 -B - "$HOME" "$OUT" <<'PY'
from pathlib import Path
import sys,os
h,o=map(Path,sys.argv[1:]); root=h/'getman'; rows=[]
for p in sorted(h.iterdir()):
 if 'getman' not in p.name.lower() or not p.is_symlink(): continue
 t=p.resolve(); status='REVIEW_INTERNAL' if t.exists() and t.is_relative_to(root) else 'HOLD'
 rows.append(f'{status}\t{p}\t{t}')
(o/'links.tsv').write_text('\n'.join(rows)+'\n'); print('Links:',len(rows)); print('Internal review:',sum(r.startswith('REVIEW_INTERNAL') for r in rows))
PY
(cd "$OUT" && sha256sum links.tsv > evidence.sha256)
printf '%s\n' "$OUT" > "$ROOT/audits/LINK_REVIEW_CURRENT"
echo "Report: $OUT"
echo 'No links removed; dependency clearance pending. Production deployment: HOLD'
