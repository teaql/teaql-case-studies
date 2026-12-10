"""Hash public wheel bytes and every installed teaql namespace file, without API discovery."""
import hashlib
import importlib.metadata
import json
from pathlib import Path
import sys
import urllib.request
import zipfile
from java_source_support import require


def main():
    lock=json.loads(Path(sys.argv[1]).read_text());download=Path(sys.argv[2])
    require(not download.exists(), 'Fresh owned download required')
    package=importlib.metadata.distribution('teaql')
    require(package.version==lock['release'] and package.read_text('direct_url.json') is None,
            'Public installed distribution required; no source override')
    wheel=lock['wheel']
    with urllib.request.urlopen(wheel['url'],timeout=60) as response:
        data=response.read(16*1024*1024+1)
    require(len(data)<=16*1024*1024 and hashlib.sha256(data).hexdigest()==wheel['sha256'], 'Exact PyPI wheel bytes')
    download.write_bytes(data)
    names={}
    with zipfile.ZipFile(download) as archive:
        for name in archive.namelist():
            if name.startswith('teaql/') and not name.endswith('/'):
                require('..' not in Path(name).parts, 'Wheel path escape')
                require(package.locate_file(name).read_bytes()==archive.read(name), 'Installed public file differs: '+name)
                names[name]=hashlib.sha256(archive.read(name)).hexdigest()
    require(len(names)==lock['namespace_files'] and hashlib.sha256(
        json.dumps(names,sort_keys=True,separators=(',',':')).encode()).hexdigest()==lock['namespace_manifest_sha256'],
        'Exact complete public wheel namespace identity required')
    installed={str(name) for name in package.files if str(name).startswith('teaql/')
        and '__pycache__/' not in str(name) and not str(name).endswith('.pyc')}
    require(installed==set(names), 'Installed namespace file set differs from the exact public wheel')
    print(json.dumps({'status':'PASS','release':package.version,'direct_url':None,
        'wheel_sha256':wheel['sha256'],'installed_namespace_files':len(names),'namespace_manifest_sha256':lock['namespace_manifest_sha256'],'scope':'File fingerprinting only; no API discovery from implementation.'}))


if __name__=='__main__':main()
