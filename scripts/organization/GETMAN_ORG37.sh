#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
ROOT="$HOME/getman"
PREV=$(cat "$ROOT/audits/CLEANUP_REVIEW_CURRENT")
(cd "$PREV" && sha256sum -c evidence.sha256)
mkdir -p "$ROOT/development/workspaces"
OUT=$(mktemp -d "$ROOT/audits/development-move.XXXXXXXX")
sudo python3 -B - "$HOME" > "$OUT/runtime.txt" <<'PY'
import os,sys,re
from pathlib import Path
pat=re.compile(re.escape(sys.argv[1])+r'/getman-[A-Za-z0-9_.-]+')
refs=set()
for p in Path('/proc').iterdir():
 if not p.name.isdigit(): continue
 for n in ['cwd','exe','root','cmdline','environ','maps']:
  try: refs.update(pat.findall(os.readlink(p/n) if n in ['cwd','exe','root'] else (p/n).read_bytes().decode(errors='replace')))
  except (FileNotFoundError,ProcessLookupError): pass
 try:
  for f in (p/'fd').iterdir():
   try: refs.update(pat.findall(os.readlink(f)))
   except (FileNotFoundError,ProcessLookupError): pass
 except (FileNotFoundError,ProcessLookupError): pass
print('\n'.join(sorted(refs)))
PY
findmnt -rn -o TARGET > "$OUT/mounts.txt"
python3 -B - "$HOME" "$PREV" "$OUT" <<'PY'
import os,sys,stat,hashlib,ctypes,subprocess
from pathlib import Path
h,p,o=map(Path,sys.argv[1:]); root=h/'getman'; dest=root/'development/workspaces'
assert dest.resolve()==dest and dest.is_dir()
refs=set((o/'runtime.txt').read_text().splitlines()); mounts=list(map(Path,(o/'mounts.txt').read_text().splitlines()))
for b in [h,root/'development/pointers']:
 for f in b.glob('GETMAN*CURRENT'):
  if not f.is_file(): continue
  assert f.stat().st_size<=8192
  t=Path(f.read_text().strip()); assert t.is_absolute() and t.exists(); pass # pointer paths preserved by compatibility links
lib=ctypes.CDLL(None,use_errno=True)
def rename(a,b):
 if lib.renameat2(-100,os.fsencode(a),-100,os.fsencode(b),1): raise OSError(ctypes.get_errno(),'renameat2 failed')
def inv(b):
 result={}; dev=b.stat().st_dev
 for d,ds,fs in os.walk(b,followlinks=False,onerror=lambda e: (_ for _ in ()).throw(e)):
  for n in ds+fs:
   f=Path(d)/n; s=f.lstat()
   if s.st_dev!=dev or s.st_uid!=os.getuid(): raise ValueError('ownership/device')
   if f.name in {'data','mysql','node_modules','venv','.venv','runtime','auto.cnf','ibdata1','mysql.ibd'}: raise ValueError('runtime or database content')
   if stat.S_ISDIR(s.st_mode): sha='dir'
   elif stat.S_ISREG(s.st_mode) and s.st_nlink==1 and not s.st_mode & 0o111:
    with f.open('rb') as z: sha=hashlib.file_digest(z,'sha256').hexdigest()
   else: raise ValueError('special/link')
   result[str(f.relative_to(b))]=(s.st_ino,s.st_mode,s.st_size,sha)
 return result
def health():
 for u in ['http://127.0.0.1:8100/api/health','https://getman.lifemedlink.com/api/health','https://getman.lifemedlink.com/']:
  subprocess.run(['curl','-fsS','--max-time','15','-o','/dev/null',u],check=True)
health(); moved=[]; skipped=0
with (o/'journal.tsv').open('x') as log:
 def record(s,a,b):
  log.write(f'{s}\t{a}\t{b}\n'); log.flush(); os.fsync(log.fileno())
 try:
  for line in (p/'workspace-retention.tsv').read_text().splitlines():
   status,_,_,a=line.split('\t'); a=Path(a); b=dest/a.name
   if status!='KEEP_POINTER_REFERENCE': continue
   if len(moved)>=204: break
   assert a.parent==h and a.name.startswith('getman-') and b==dest/a.name
   if a.is_symlink() or not a.is_dir() or os.path.lexists(b) or a.stat().st_dev!=dest.stat().st_dev or a.stat().st_uid!=os.getuid() or any(Path(r).is_relative_to(a) for r in refs) or any(m.is_relative_to(a) for m in mounts): skipped+=1; continue
   if a.name.startswith(('getman-b06a2.','getman-login02b.','getman-fe17f18.')): skipped+=1; continue
   try: before=inv(a)
   except ValueError as e: print('SKIP',a.name,str(e)); skipped+=1; continue
   inode=a.stat().st_ino; record('PREPARE',a,b); rename(a,b); moved.append((a,b,inode)); a.symlink_to(b,target_is_directory=True)
   assert a.resolve()==b and b.stat().st_ino==inode and inv(b)==before
   record('VERIFIED',a,b); print('ARCHIVED',a.name)
  health()
 except BaseException:
  for a,b,i in reversed(moved):
   if b.is_dir() and not b.is_symlink() and b.stat().st_ino==i:
    if a.is_symlink() and a.resolve()==b: a.unlink()
    if not os.path.lexists(a): rename(b,a); record('ROLLED_BACK',a,b)
   else: print('MANUAL REVIEW',a,b)
  raise
print('Relocated:',len(moved),'Skipped:',skipped,'Content deleted: 0')
PY
(cd "$OUT" && sha256sum runtime.txt mounts.txt journal.tsv > evidence.sha256 && sha256sum -c evidence.sha256)
printf '%s\n' "$OUT" > "$ROOT/audits/DEVELOPMENT_MOVE_CURRENT"
echo 'Production deployment: HOLD'
