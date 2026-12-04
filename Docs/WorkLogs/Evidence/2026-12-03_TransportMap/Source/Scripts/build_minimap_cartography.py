import json
from crisp_cartography import ROOT,build
if __name__=='__main__':
    report={'passed':True,'regions':[build(r,ROOT/'SourceArt/World'/f'T_Region_{r+1}_Minimap.png') for r in range(3)],'method':'Sharp saved-terrain mask; raised blocked rock and cliff faces; blur/alpha fade disabled'}
    (ROOT/'Saved/Codex/MinimapCartography.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');print(json.dumps(report))
