"""Validate documentation/evidence only. Does not import unreal or run helpers."""
from pathlib import Path
import datetime
import hashlib
import json
import re
import subprocess
import sys

ARCHIVE=Path(__file__).resolve().parent
REPO=ARCHIVE.parents[3]
OUTPUT=ARCHIVE/'DocumentationValidation.json'
errors=[]
manifest=json.loads((ARCHIVE/'manifest.json').read_text(encoding='utf-8'))
indexed_verified=0
for item in manifest['files']:
    p=ARCHIVE/item['archive']
    if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=item['sha256']:
        errors.append('archive hash mismatch: '+item['archive'])
    index_path=':'+p.relative_to(REPO).as_posix()
    indexed=subprocess.run(['git','show',index_path],cwd=REPO,capture_output=True)
    if indexed.returncode==0:
        if p.suffix.lower()=='.png':
            matches=('oid sha256:'+item['sha256']).encode() in indexed.stdout
        else:
            matches=hashlib.sha256(indexed.stdout).hexdigest()==item['sha256']
        if matches:indexed_verified+=1
        else:errors.append('index bytes/LFS object hash mismatch: '+item['archive'])

json_count=0
for p in ARCHIVE.glob('*.json'):
    if p==OUTPUT:continue
    json.loads(p.read_text(encoding='utf-8-sig'));json_count+=1
before=hashlib.sha256((ARCHIVE/'metrics.json').read_bytes()).hexdigest()
subprocess.run([sys.executable,str(ARCHIVE/'recompute_metrics.py')],check=True,capture_output=True)
after=hashlib.sha256((ARCHIVE/'metrics.json').read_bytes()).hexdigest()
if before!=after:errors.append('metrics changed on deterministic recalculation')

markdown=[REPO/'AGENTS.md',REPO/'README.md',*sorted((REPO/'Docs').rglob('*.md'))]
link_count=0
for p in markdown:
    body=p.read_text(encoding='utf-8-sig')
    if not body.endswith('\n'):errors.append('missing final newline: '+p.relative_to(REPO).as_posix())
    if any(line.rstrip()!=line for line in body.splitlines()):errors.append('trailing whitespace: '+p.relative_to(REPO).as_posix())
    for target in re.findall(r'\[[^\]]+\]\(([^)]+)\)',p.read_text(encoding='utf-8-sig')):
        target=target.strip('<>').split('#',1)[0]
        if not target or '://' in target or target.startswith('mailto:'):continue
        link_count+=1
        if not (p.parent/target).exists():errors.append('missing link in '+p.relative_to(REPO).as_posix()+': '+target)

patterns=[
    r'\bgh[pousr]_[A-Za-z0-9]{20,}',
    r'(?i)SecurityToken\s*=\s*[A-Za-z0-9_-]{12,}',
    r'(?i)(?:LoginId|EpicAccountId)\s*:\s*[a-f0-9]{24,}',
    r'(?i)C:[\\/]Users[\\/](?!<)[^\\/\s]+',
    r'(?i)[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}',
]
scanned=0
for p in [REPO/'AGENTS.md',REPO/'README.md',*sorted((REPO/'Docs').rglob('*'))]:
    if not p.is_file() or p.suffix.lower() not in ['.md','.py','.json','.log']:continue
    scanned+=1
    text=p.read_text(encoding='utf-8-sig')
    if any(re.search(pattern,text) for pattern in patterns):
        errors.append('sensitive-pattern match (value withheld): '+p.relative_to(REPO).as_posix())

tracked=subprocess.check_output(['git','diff','HEAD','--name-only','-z'],cwd=REPO).decode('utf-8').strip('\0').split('\0')
untracked=subprocess.check_output(['git','ls-files','--others','--exclude-standard','-z'],cwd=REPO).decode('utf-8').strip('\0').split('\0')
tracked=[name for name in tracked if name]
untracked=[name for name in untracked if name]
for name in tracked+untracked:
    if name not in ['AGENTS.md','README.md','.gitattributes'] and not name.startswith('Docs/'):
        errors.append('change outside documentation scope: '+name)
runtime_changes=[name for name in tracked if name.startswith(('Source/','Scripts/','Config/','Content/'))]
images=sorted(ARCHIVE.glob('*.png'))
for p in images:
    attr=subprocess.check_output(['git','check-attr','filter','--',str(p.relative_to(REPO))],cwd=REPO).decode()
    if not attr.rstrip().endswith(': lfs'):errors.append('PNG missing LFS attribute: '+p.name)
archive_paths=[str(p.relative_to(REPO)) for p in ARCHIVE.iterdir() if p.is_file()]
ignored=subprocess.run(['git','check-ignore','--',*archive_paths],cwd=REPO,capture_output=True)
if ignored.returncode not in [0,1]:errors.append('git check-ignore failed')
if ignored.stdout:errors.append('evidence unexpectedly ignored by Git')
report={
    'validated_at_kst':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(),
    'kind':'documentation and historical evidence validation only',
    'baseline_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=REPO).decode().strip(),
    'archived_source_files':len(manifest['files']),
    'indexed_archive_hashes_verified':indexed_verified,
    'archived_source_bytes':sum(x['bytes'] for x in manifest['files']),
    'markdown_files':len(markdown),'local_links_checked':link_count,'json_files_parsed_excluding_this_report':json_count,
    'text_files_scanned_for_sensitive_patterns':scanned,
    'metrics_recalculation_identical':before==after,
    'png_lfs_attributes_checked':len(images),
    'evidence_unexpectedly_ignored':bool(ignored.stdout),
    'source_config_scripts_content_changed':runtime_changes,
    'new_game_tests_run':False,'new_build_run':False,
    'errors':errors,'passed':not errors,
    'limits':'Pattern scan is not a proof of absence of all secrets. Historical test passes are not reruns. PNG binary metadata/visual privacy review is not automated by this script.'
}
OUTPUT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps(report,ensure_ascii=True,indent=2))
if errors:sys.exit(1)
