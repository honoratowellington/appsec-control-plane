"""Wrap actual scanner artifacts. Run only after both scanners succeed."""
import argparse,json
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--trivy',required=True);p.add_argument('--sarif',required=True);p.add_argument('--revision',required=True);p.add_argument('--out',required=True);a=p.parse_args()
d={'revision':a.revision,'reports':[{'format':'trivy','completed':['SCA','IAC','SECRETS'],'data':json.loads(Path(a.trivy).read_text())},{'format':'sarif','module':'SAST','completed':['SAST'],'data':json.loads(Path(a.sarif).read_text())}]};Path(a.out).write_text(json.dumps(d))
