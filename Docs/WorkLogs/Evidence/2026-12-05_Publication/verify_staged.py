"""Verify index bytes/LFS payloads and immutable evidence; never inspect private config."""
import ast,hashlib,json,re,subprocess
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[4]
OUT=Path(__file__).with_name('precommit_verification.json')
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT)
def digest(data):return hashlib.sha256(data).hexdigest()
def main():
    paths=[p.decode('utf-8') for p in git('diff','--cached','--name-only','-z','--diff-filter=ACMR').split(b'\0') if p]
    assert paths,'Nothing staged'
    entries={}
    for row in git('ls-files','--stage','-z').split(b'\0'):
        if not row:continue
        metadata,name=row.split(b'\t',1);mode,oid,stage=metadata.split()
        if name.decode('utf-8') in paths:
            assert stage==b'0','Unresolved merge entry';entries[name.decode('utf-8')]=oid.decode()
    ids=list(set(entries.values()))
    raw=subprocess.check_output(['git','cat-file','--batch'],input=('\n'.join(ids)+'\n').encode(),cwd=ROOT)
    objects={};offset=0
    for _ in ids:
        end=raw.index(b'\n',offset);oid,kind,size=raw[offset:end].split();size=int(size)
        assert kind==b'blob';objects[oid.decode()]=raw[end+1:end+1+size];offset=end+size+2
    staged={name:objects[oid] for name,oid in entries.items()}
    binary={'.uasset','.umap','.ubulk','.uexp','.wav','.png','.jpg','.tga','.exr','.fbx','.blend','.psd'}
    patterns={
        'engine_security_token':rb'(?mi)^\s*SecurityToken\s*=\s*(?![<\[;#])\S{12,}',
        'github_token':rb'gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}',
        'openai_key':rb'sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,}',
        'aws_access_key':rb'AKIA[A-Z0-9]{16}',
        'private_key':rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',
        'personal_crash_id':rb'(?:LoginId|EpicAccountId):[a-fA-F0-9]{20,}',
        'transfer_ticket':rb'FGTransfer=[A-Za-z0-9_-]{24,}',
        'literal_ticket':rb'"ticket"\s*:\s*"[A-Za-z0-9_-]{24,}"'}
    findings=[];lfs=0;python_count=0;json_count=0;normalized=[];payloads={};archived_python_errors=[]
    for name,data in staged.items():
        p=Path(name);assert p.name.lower()!='defaultengine.ini','Private engine config staged'
        assert p.parts[0] in ['Source','Scripts','Content','SourceArt','Docs'] or name in ['.gitattributes','Config/WorldDesign.json','Config/FieldRaidZones.json','Config/MapLandmarks.json'],name
        if p.suffix.lower() in binary:
            match=re.fullmatch(rb'version https://git-lfs.github.com/spec/v1\noid sha256:([0-9a-f]{64})\nsize ([0-9]+)\n',data)
            assert match,'Expected LFS pointer: '+name
            source=ROOT/p;expected=match[1].decode();assert source.stat().st_size==int(match[2]) and digest(source.read_bytes())==expected,'LFS payload mismatch: '+name
            payloads[name]=expected;lfs+=1;continue
        payloads[name]=digest(data)
        for label,pattern in patterns.items():
            if re.search(pattern,data):findings.append({'path':name,'pattern':label})
        if p.suffix=='.py':
            try:ast.parse(data.decode('utf-8-sig'),filename=name);python_count+=1
            except SyntaxError:
                if p.parts[0]=='Scripts':raise
                archived_python_errors.append(name)
        if p.suffix=='.json':json.loads(data.decode('utf-8-sig'));json_count+=1
        source=(ROOT/p).read_bytes()
        if source!=data:
            assert source.replace(b'\r\n',b'\n')==data,'Unexpected index/worktree byte difference: '+name
            normalized.append(name)
    if findings:
        print(json.dumps({'passed':False,'sensitive_patterns':findings}));raise RuntimeError('Sensitive-data candidate; values intentionally omitted')
    archive_count=0;manifests=0;unknown=[]
    for name,data in staged.items():
        if Path(name).name!='manifest.json' or not name.startswith('Docs/WorkLogs/Evidence/'):continue
        manifest=json.loads(data);items=manifest.get('files',[])
        if not items:continue
        manifests+=1
        for item in items:
            if not isinstance(item,dict) or 'sha256' not in item or not ('archive' in item or 'path' in item):unknown.append(name);continue
            candidate=(Path(name).parent/item.get('archive',item.get('path'))).as_posix()
            assert candidate in payloads,'Missing archived payload in staged scope: '+candidate
            assert payloads[candidate]==item['sha256'],'Archived digest mismatch: '+candidate
            archive_count+=1
    assert not unknown,'Unsupported manifest entries: '+str(sorted(set(unknown)))
    report={'passed':True,'staged_files':len(paths),'by_root':dict(Counter(Path(p).parts[0] for p in paths)),
      'lfs_payloads':lfs,'python_ast_files':python_count,'json_files':json_count,
      'archive_manifests':manifests,'archive_payload_digests':archive_count,
      'source_lf_normalization':normalized,'archived_python_syntax_errors_preserved':archived_python_errors,
      'sensitive_pattern_findings':0,'excluded':['Config/DefaultEngine.ini','Saved','Binaries','Intermediate'],
      'scope':'Exact index bytes and LFS payloads, no new gameplay/build execution'}
    OUT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':main()
