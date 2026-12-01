"""Check staged publication scope, LFS payloads and source/evidence hashes."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

PROJECT=Path(__file__).resolve().parents[5]


def git(*args):return subprocess.check_output(['git',*args],cwd=PROJECT)


paths=[p.decode() for p in git('diff','--cached','--name-only','-z').split(b'\0') if p]
assert paths,'Stage the intended changes first'
binary={'.uasset','.umap','.png','.jpg','.wav','.fbx','.exr'}
patterns=[rb'(?m)^\s*SecurityToken=\S+',rb'gh[pousr]_[A-Za-z0-9]{20,}',
          rb'github_pat_[A-Za-z0-9_]{20,}',rb'LoginId:[a-f0-9]{20,}',rb'EpicAccountId:[a-f0-9]{20,}']
lfs=0
for path in paths:
    p=Path(path)
    assert path=='Config/WorldDesign.json' or p.parts[0] in ['Content','SourceArt','Source','Scripts','Docs'],path
    assert not any(part in ['Saved','Binaries','Intermediate','Private','PythonPackages'] for part in p.parts),path
    staged=git('show',':'+path)
    if p.suffix in binary:
        match=re.fullmatch(rb'version https://git-lfs.github.com/spec/v1\noid sha256:([0-9a-f]{64})\nsize ([0-9]+)\n',staged)
        assert match,'Missing/noncanonical LFS pointer: '+path
        raw=(PROJECT/p).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==match[1].decode() and len(raw)==int(match[2]),'LFS payload mismatch: '+path
        lfs+=1
    else:
        assert not any(re.search(pattern,staged) for pattern in patterns),'Sensitive-data pattern: '+path
        if p.suffix=='.py':compile(staged.decode('utf-8-sig'),path,'exec')

manifest_path='Docs/WorkLogs/Evidence/2026-11-30/ZoneBossTerrain/manifest.json'
manifest=json.loads(git('show',':'+manifest_path))
def payload_digest(path):
    raw=git('show',':'+path)
    match=re.search(rb'\noid sha256:([0-9a-f]{64})\n',raw)
    return match[1].decode() if raw.startswith(b'version https://git-lfs.github.com/spec/v1\n') and match else hashlib.sha256(raw).hexdigest()
for item in manifest['implementation_files']:
    assert payload_digest(item['path'])==item['sha256'],'Staged implementation mismatch: '+item['path']
archives=0
for relative in ['Docs/WorkLogs/Evidence/2026-11-30','Docs/WorkLogs/Evidence/2026-11-30/ZoneBossTerrain']:
    m=json.loads(git('show',':'+relative+'/manifest.json'))
    for item in m['files']:
        assert payload_digest(relative+'/'+item['archive'])==item['sha256'],'Staged archive mismatch: '+item['archive']
        archives+=1
print(json.dumps({'passed':True,'staged_files':len(paths),'lfs_payloads':lfs,
                  'current_implementation_hashes':len(manifest['implementation_files']),
                  'archived_payload_hashes':archives,'scope':'index bytes/LFS payloads, not a new gameplay test'}))
