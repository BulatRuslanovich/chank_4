import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen

action = sys.argv[1]
req = Request('http://127.0.0.1:8766/' + action, data=b'{}',
              headers={'Authorization': Path('/state/local.key').read_text()})
with urlopen(req, timeout=180) as r:
    print(json.load(r)['message'])
