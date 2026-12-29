import json
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

if len(sys.argv) != 2 or sys.argv[1] not in ('check', 'backup', 'wake', 'sleep'):
    sys.exit('control.py {check|backup|wake|sleep}')
action = sys.argv[1]
req = Request('http://127.0.0.1:8766/' + action, data=b'{}',
              headers={'Authorization': Path('/state/local.key').read_text()})
try:
    with urlopen(req, timeout=180) as r:
        print(json.load(r)['message'])
except HTTPError as exc:
    sys.exit(json.load(exc).get('error', str(exc)))
