"""Install the offline map generator's pinned wheel into ignored local files."""
import hashlib
import io
import json
from pathlib import Path
import urllib.request
import zipfile

root=Path(__file__).resolve().parent.parent
metadata=json.load(urllib.request.urlopen('https://pypi.org/pypi/numpy/2.3.5/json'))
wheel=next(x for x in metadata['urls'] if x['filename'].endswith('cp311-cp311-win_amd64.whl'))
raw=urllib.request.urlopen(wheel['url']).read()
assert hashlib.sha256(raw).hexdigest()==wheel['digests']['sha256']
destination=(root/'Saved/Codex/PythonPackages').resolve();destination.mkdir(parents=True,exist_ok=True)
with zipfile.ZipFile(io.BytesIO(raw)) as archive:
    assert all((destination/name).resolve().is_relative_to(destination) for name in archive.namelist())
    archive.extractall(destination)
print('NumPy 2.3.5 installed locally for Python 3.11 map generation; no runtime game dependency.')
