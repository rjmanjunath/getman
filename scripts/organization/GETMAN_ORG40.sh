#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
ROOT="$HOME/getman"
OUT=$(mktemp -d "$ROOT/audits/home-path-review.XXXXXXXX")
python3 -B - "$HOME" "$OUT" <<'PY2'
import sys,os,re
from pathlib import Path
h,o=map(Path,sys.argv[1:]); r=h/'getman'; links={p.name for p in h.iterdir() if p.is_symlink() and 'getman' in p.name.lower()}; hits=set(); skipped=0
pat=re.compile(re.escape(str(h)).encode()+rb'/([A-Za-z0-9_.-]+)')
for base in [r/'backend',r/'frontend',r/'config',r/'development',r/'scripts',r/'archive']:
 for d,ds,fs in os.walk(base,followlinks=False):
  ds[:]=[n for n in ds if n not in {'node_modules','.venv','venv','.git','data','runtime','mysql'} and not (Path(d)/n).is_symlink()]
  for n in fs:
   p=Path(d)/n
   try:
    if p.is_symlink() or not p.is_file() or p.stat().st_size>4*1024*1024: skipped+=1; continue
    for m in pat.findall(p.read_bytes()):
     name=m.decode('ascii');
     if name in links: hits.add((name,str(p)))
   except OSError: skipped+=1
(o/'references.tsv').write_text(''.join(f'{a}\t{b}\n' for a,b in sorted(hits)))
(o/'coverage.txt').write_text(f'Skipped files: {skipped}\nExcluded dependency/runtime directories and external configurations; not clearance for deletion.\n')
print('Reference pairs:',len(hits),'Skipped files:',skipped)
PY2
(cd "$OUT" && sha256sum references.tsv coverage.txt > evidence.sha256)
printf '%s\n' "$OUT" > "$ROOT/audits/HOME_PATH_REVIEW_CURRENT"
echo "Report: $OUT"
