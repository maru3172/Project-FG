"""Preserve the final engine-upgrade evidence without reading excluded config."""
import ast
import hashlib
import json
from pathlib import Path
import re
import shutil

EVIDENCE = Path(__file__).resolve().parent
ROOT = EVIDENCE.parents[3]

def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def save(name, value):
    path = EVIDENCE/name
    if path.exists():
        raise FileExistsError(path)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')

def digest(path):
    return hashlib.file_digest(path.open('rb'), 'sha256').hexdigest()

def inventory(folder, suffixes=None):
    return {p.relative_to(ROOT).as_posix(): {'sha256': digest(p), 'bytes': p.stat().st_size}
            for p in sorted((ROOT/folder).rglob('*')) if p.is_file()
            and (suffixes is None or p.suffix in suffixes)}

def compare(before, after):
    old = {r['path']: r for r in before}
    changed = [p for p in old.keys() & after.keys()
               if old[p]['sha256'].lower() != after[p]['sha256'].lower()]
    missing = sorted(old.keys()-after.keys())
    added = sorted(after.keys()-old.keys())
    return {'passed': not (changed or missing or added), 'files': len(after),
            'changed': sorted(changed), 'missing': missing, 'added': added}

assets = inventory('Content', {'.uasset', '.umap'})
asset_result = compare(read(EVIDENCE/'AssetsBefore.json'), assets)
save('AssetsAccepted.json', asset_result)
sources = inventory('Source')
source_result = compare(read(EVIDENCE/'SourceCandidate07.json'), sources)
save('SourceAccepted.json', source_result)
scripts = sorted((ROOT/'Scripts').rglob('*.py'))
for script in scripts:
    ast.parse(script.read_text(encoding='utf-8-sig'), filename=str(script))
save('PythonAccepted.json', {'passed': True, 'files': len(scripts),
                              'method': 'AST parse; no bytecode/cache writes'})

ui = read(EVIDENCE/'EngineFontUIRun.json')
run = Path(ui['run_dir'])
log_results = []
for role in ('client1',):
    log = run/(role+'.log')
    lines = log.read_text(encoding='utf-8', errors='replace').splitlines()
    errors = [line for line in lines if re.search(
        r'\bError:|\bFatal:|Assertion failed|Ensure condition failed', line)]
    null_font = [line for line in lines if re.search(r'null UFont', line, re.I)]
    log_results.append({'role': role, 'log': str(log), 'error_lines': len(errors),
                        'null_font_warning_lines': len(null_font)})
server = read(EVIDENCE/'ServerFontValidation.json')
save('AcceptedRuntimeLogs.json', {'passed': server['passed'] and all(r['error_lines']==0 and
     r['null_font_warning_lines']==0 for r in log_results), 'roles': log_results,
     'dedicated': server, 'scope': 'Client render from SourceCandidate06; final SourceCandidate07 only adds dedicated-server exclusion. Final minimal dedicated world spawns both HUDs. Final three-region UI replay was resource-stopped; earlier region2/3 font errors are preserved.'})

manifest = []
def archive(source, filename):
    target = EVIDENCE/filename
    if target.exists():
        raise FileExistsError(target)
    shutil.copyfile(source, target)
    assert digest(source)==digest(target)
    manifest.append({'source': str(source.relative_to(ROOT)), 'archive': filename,
                     'sha256': digest(target), 'bytes': target.stat().st_size})

archive(ROOT/'Saved/Codex/DedicatedServer/LateJoinHeadlessRetry.json', 'LateJoinHeadlessAccepted.json')
for image in ui['images']:
    archive(Path(image), Path(image).name)
for report_name, prefix in (('FinalUIRun.json', 'MissingCoreStyle'),
                             ('FontFallbackUIRun.json', 'MissingNullFont')):
    failed = read(EVIDENCE/report_name)
    for index in (0, 1):
        archive(Path(failed['images'][index]), prefix+('Field.png' if index==0 else 'Map.png'))
save('FinalArchiveManifest.json', manifest)
assert asset_result['passed'] and source_result['passed'] and ui['passed'] and server['passed']
print(json.dumps({'assets': asset_result, 'source': source_result,
                  'python_files': len(scripts), 'archived_files': len(manifest)}))
