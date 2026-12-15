"""Local demonstration adapter; converts a vulnerability-only Trivy report.
Does not attest scanner execution or authorize merges. No network access.
"""
import argparse
import json
import re
from pathlib import Path


def convert(report, revision):
    if not re.fullmatch(r'[A-Za-z0-9._/-]{1,100}', revision):
        raise ValueError('Invalid revision')
    if not isinstance(report, dict) or report.get('SchemaVersion') != 2 or not isinstance(report.get('Results'), list):
        raise ValueError('Expected Trivy SchemaVersion 2 and Results array')
    results, total = [], 0
    for result in report['Results']:
        if not isinstance(result, dict) or not isinstance(result.get('Target'), str):
            raise ValueError('Invalid Trivy result')
        if any(result.get(k) for k in ('Secrets', 'Misconfigurations', 'Licenses')):
            raise ValueError('Use a vulnerability-only report; other finding types are unsupported here')
        vulns = result.get('Vulnerabilities')
        if vulns is None:
            vulns = []
        if not isinstance(vulns, list):
            raise ValueError('Invalid vulnerability list')
        items = []
        for v in vulns:
            if not isinstance(v, dict) or not isinstance(v.get('VulnerabilityID'), str) or not v['VulnerabilityID']:
                raise ValueError('Missing vulnerability identifier')
            clean = {}
            for field in ('VulnerabilityID', 'PkgName', 'Severity', 'FixedVersion'):
                val = v.get(field)
                if val is not None:
                    if not isinstance(val, str):
                        raise ValueError(f'Invalid {field}')
                    clean[field] = val
            cwes = v.get('CweIDs')
            if cwes is not None:
                if not isinstance(cwes, list) or not all(isinstance(x, str) for x in cwes):
                    raise ValueError('Invalid CWE list')
                clean['CweIDs'] = cwes
            items.append(clean)
            total += 1
            if total > 5000:
                raise ValueError('More than 5000 findings; v0.2 cannot ingest complete report')
        results.append({'Target': result['Target'], 'Vulnerabilities': items})
    bundle = {'revision': revision, 'reports': [{'format': 'trivy', 'completed': ['SCA'], 'data': {'SchemaVersion': 2, 'Results': results}}]}
    payload = json.dumps(bundle, ensure_ascii=True, separators=(',', ':'))
    if len(payload.encode('utf-8')) > 1_950_000:
        raise ValueError('Report exceeds safe size for v0.2; do not truncate or claim full coverage')
    return payload, total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--revision', required=True)
    args = parser.parse_args()
    if args.report.resolve() == args.output.resolve():
        parser.error('Output must differ from input')
    if args.report.stat().st_size > 100_000_000:
        parser.error('Input too large for this demo')
    def unique(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError('Duplicate JSON key')
            obj[key] = value
        return obj
    try:
        payload, count = convert(json.loads(args.report.read_text(encoding='utf-8-sig'), object_pairs_hook=unique), args.revision)
        with args.output.open('x', encoding='utf-8') as stream:
            stream.write(payload)
    except (ValueError, OSError) as exc:
        parser.exit(2, f'Conversion refused: {exc}\n')
    print(f'{count} source findings, SCA only; unverified evidence. {args.output}')

if __name__ == '__main__':
    main()
