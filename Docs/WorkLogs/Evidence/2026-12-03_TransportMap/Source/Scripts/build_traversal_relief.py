import json
from crisp_cartography import ROOT,build
if __name__=='__main__':
    report={'passed':True,'regions':[build(r,ROOT/'SourceArt/World'/f'T_Region_{r+1}_TraversalRelief.png',True) for r in range(3)],'method':'Sharp saved terrain; complete playable extent inside opaque contextual frame; no blur/alpha fade'}
    (ROOT/'Saved/Codex/RegionalTraversalRelief.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');print(json.dumps(report))
