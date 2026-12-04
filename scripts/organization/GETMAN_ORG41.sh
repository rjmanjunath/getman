#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
ROOT="$HOME/getman"
PREV=$(cat "$ROOT/audits/HOME_PATH_REVIEW_CURRENT")
(cd "$PREV" && sha256sum -c evidence.sha256)
OUT=$(mktemp -d "$ROOT/audits/link-cleanup-plan.XXXXXXXX")
python3 -B - "$HOME" "$PREV" "$OUT" <<'PY2'
import sys
from pathlib import Path
h,p,o=map(Path,sys.argv[1:]); refs={l.split('\t',1)[0] for l in (p/'references.tsv').read_text().splitlines()}; rows=[]
for f in sorted(h.iterdir()):
 if f.is_symlink() and 'getman' in f.name.lower():
  rows.append(f'{"KEEP_REFERENCED" if f.name in refs else "HOLD_UNVERIFIED"}\t{f}\t{f.resolve()}')
(o/'plan.tsv').write_text('\n'.join(rows)+'\n'); print('Links reviewed:',len(rows),'Removed: 0')
PY2
(cd "$OUT" && sha256sum plan.tsv > evidence.sha256)
echo "Report: $OUT"
