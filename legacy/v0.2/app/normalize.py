"""Normalize scanner output without storing source snippets or secret matches."""
import hashlib
import json
import unicodedata
import re

SEVERITIES = ('CRITICAL','HIGH','MEDIUM','LOW','INFO','UNKNOWN')
MODULES = ('SAST','SCA','IAC','SECRETS','CONTAINER','DAST','CSPM','LICENSE')

def clean(value, limit=250):
    if value is None: return ''
    if not isinstance(value,(str,int,float)) or isinstance(value,bool): raise ValueError('Invalid metadata scalar')
    return ''.join(' ' if unicodedata.category(ch) in ('Cc','Cf','Cs') else ch for ch in str(value)[:limit])

def severity(value):
    val = str(value or '').upper()
    return {'MODERATE':'MEDIUM','INFORMATIONAL':'INFO'}.get(val, val if val in SEVERITIES else 'UNKNOWN')

def identifiers(values, prefix):
    return sorted(set(x.upper() for x in re.findall(r'\b'+prefix+r'-[0-9]+(?:-[0-9]+)?\b', str(values), re.I)))[:25]

def finding(module, tool, rule, sev, location='', package='', fixed='', cwe=None, cve=None):
    if module not in MODULES: raise ValueError('Unknown module')
    # Hash full metadata before display truncation; encode fields without delimiter ambiguity.
    key = hashlib.sha256(json.dumps([module,tool,rule,location,package],ensure_ascii=True,separators=(',',':')).encode()).hexdigest()
    rule, location, package = clean(rule), clean(location), clean(package)
    cwes, cves = identifiers(cwe, 'CWE'), identifiers([cve, rule], 'CVE')
    # Do not accept arbitrary scanner messages, source excerpts, URLs or Match fields.
    return dict(module=module, tool=tool, rule=rule, severity=severity(sev), location=location,
                package=package, fixed=clean(fixed), cwe=cwes, cve=cves, fingerprint=key)

def trivy(data, module=None):
    if not isinstance(data, dict) or not isinstance(data.get('Results'), list) or data.get('SchemaVersion') != 2:
        raise ValueError('Expected Trivy JSON with SchemaVersion and Results array')
    out=[]
    mapping={'Vulnerabilities':module or 'SCA','Misconfigurations':'IAC','Secrets':'SECRETS','Licenses':'LICENSE'}
    if module not in (None,'SCA','CONTAINER'): raise ValueError('Invalid Trivy vulnerability module')
    for result in data['Results']:
        target=result.get('Target','')
        for section, mod in mapping.items():
            items=result.get(section,[])
            if items is None: items=[]
            if not isinstance(items,list): raise ValueError('Invalid Trivy section')
            for item in items:
                if section=='Misconfigurations' and item.get('Status') =='PASS': continue
                if section=='Misconfigurations' and item.get('Status') not in (None,'FAIL'): raise ValueError('Unknown misconfiguration status')
                rule=item.get('VulnerabilityID') or item.get('ID') or item.get('RuleID') or item.get('Name') or 'unknown'
                line=item.get('StartLine')
                loc=f'{target}:{line}' if line else target
                if len(out)>=5000: raise ValueError('Too many findings')
                out.append(finding(mod,'trivy',rule,item.get('Severity'),loc,item.get('PkgName'),item.get('FixedVersion'),item.get('CweIDs')))
    return out

def sarif(data, module):
    if module not in MODULES or module=='SECRETS': raise ValueError('SARIF module invalid; use redacted Trivy secrets report')
    if data.get('version')!='2.1.0' or not isinstance(data.get('runs'),list) or not data['runs']: raise ValueError('Expected SARIF 2.1.0 runs')
    out=[]
    for run in data['runs']:
        if not isinstance(run.get('results'),list) or not isinstance(run.get('tool',{}).get('driver',{}).get('name'),str): raise ValueError('Incomplete SARIF run')
        if any(x.get('executionSuccessful') is False for x in run.get('invocations',[])): raise ValueError('SARIF scanner invocation failed')
        driver=run.get('tool',{}).get('driver',{})
        tool=clean(driver.get('name') or 'sarif',80)
        rules={r.get('id'):r for r in driver.get('rules',[])}
        for item in run.get('results',[]):
            rule=item.get('ruleId','unknown'); props=rules.get(rule,{}).get('properties',{}) | item.get('properties',{})
            score=props.get('security-severity'); sev='UNKNOWN'
            if score is not None:
                try:
                    n=float(score)
                    if 0<=n<=10: sev='CRITICAL' if n>=9 else 'HIGH' if n>=7 else 'MEDIUM' if n>=4 else 'LOW' if n>0 else 'INFO'
                except (ValueError,TypeError): pass
            if sev=='UNKNOWN': sev=severity(props.get('severity'))
            # SARIF error/warning is not necessarily a CVSS severity.
            locs=item.get('locations') or [{}]; phys=locs[0].get('physicalLocation',{})
            loc=phys.get('artifactLocation',{}).get('uri',''); line=phys.get('region',{}).get('startLine')
            if len(out)>=5000: raise ValueError('Too many findings')
            out.append(finding(module,tool,rule,sev,f'{loc}:{line}' if line else loc,cwe=props.get('tags',[])))
    return out

def normalize_report(fmt, report, module=None):
    if fmt=='trivy': return trivy(report,module)
    if fmt=='sarif': return sarif(report,module)
    raise ValueError('Unsupported scanner format')

def evaluate(findings, completed, required, threshold='CRITICAL'):
    if threshold not in SEVERITIES[:4]: raise ValueError('Invalid policy threshold')
    if not required or any(m not in MODULES for m in required): raise ValueError('Required modules invalid')
    missing=sorted(set(required)-set(completed))
    blocking=[f for f in findings if f['severity']=='UNKNOWN' or SEVERITIES.index(f['severity'])<=SEVERITIES.index(threshold)]
    return {'decision':'BLOCK' if missing or blocking else 'PASS','missing':missing,'blocking':len(blocking),'threshold':threshold}

def bundle(data, required, threshold):
    reports=data.get('reports')
    if not isinstance(reports,list) or not reports or len(reports)>25: raise ValueError('1–25 reports required')
    findings={}; completed=set()
    for r in reports:
        fmt=r.get('format'); declared=r.get('completed')
        if not isinstance(declared,list) or not declared or any(m not in MODULES for m in declared): raise ValueError('Invalid completed modules')
        allowed=({'SCA','IAC','SECRETS','LICENSE'} if r.get('module')!='CONTAINER' else {'CONTAINER','IAC','SECRETS','LICENSE'}) if fmt=='trivy' else {r.get('module')}
        if not set(declared)<=allowed: raise ValueError('Report format cannot represent declared modules')
        for f in normalize_report(fmt,r.get('data'),r.get('module')):
            if f['module'] not in declared: raise ValueError('Finding module not declared')
            old=findings.get(f['fingerprint'])
            if not old or f['severity']=='UNKNOWN' or (old['severity']!='UNKNOWN' and SEVERITIES.index(f['severity'])<SEVERITIES.index(old['severity'])): findings[f['fingerprint']]=f
        if len(findings)>5000: raise ValueError('Too many findings')
        completed.update(declared)
    if len(findings)>5000: raise ValueError('Too many findings')
    fs=list(findings.values())
    return fs,sorted(completed),evaluate(fs,completed,required,threshold)
