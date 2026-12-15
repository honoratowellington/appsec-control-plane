"""Trusted runner adapter. Raw reports remain local; only supported metadata transmitted."""
import argparse,json,os,sys,urllib.request,urllib.error
from urllib.parse import urlsplit
from pathlib import Path
from app.normalize import bundle

def main():
    p=argparse.ArgumentParser(); p.add_argument('bundle'); p.add_argument('--required',default='SAST,SCA,IAC,SECRETS'); p.add_argument('--threshold',default='CRITICAL'); p.add_argument('--publish',action='store_true'); p.add_argument('--allow-unverified-local',action='store_true',help='Demo only; never use as required merge check'); a=p.parse_args()
    try:
        from app.server import strict_json,MAX_BODY,advisory_gate
        path=Path(a.bundle)
        if path.stat().st_size>MAX_BODY: raise ValueError('Bundle too large')
        d=strict_json(path.read_bytes()); fs,completed,gate=bundle(d,a.required.split(','),a.threshold)
        if a.publish:
            url=os.environ['APPSEC_URL'].rstrip('/'); token=os.environ['APPSEC_CI_TOKEN']; d['project']=os.environ['APPSEC_PROJECT']
            u=urlsplit(url)
            if u.username or u.password or u.query or u.fragment or u.path or u.hostname not in ('127.0.0.1','localhost') or u.scheme!='http': raise ValueError('Only local pilot endpoint supported')
            # Preserve source schema while removing report fields that may contain source or raw matches.
            for r in d['reports']:
                raw=r['data']
                if r['format']=='trivy':
                    r['data']={'SchemaVersion':raw['SchemaVersion'],'Results':[{ 'Target':x.get('Target',''), **{k:[{key:i[key] for key in ('VulnerabilityID','ID','RuleID','Name','Severity','PkgName','FixedVersion','CweIDs','Status','StartLine') if key in i} for i in (x.get(k) or [])] for k in ('Vulnerabilities','Misconfigurations','Secrets','Licenses')}} for x in raw['Results']]}
                elif r['format']=='sarif':
                    def props(x): return {k:x[k] for k in ('severity','security-severity','tags') if k in x}
                    r['data']={'version':raw['version'],'runs':[{'tool':{'driver':{'name':run.get('tool',{}).get('driver',{}).get('name','sarif'),'rules':[{'id':z.get('id'),'properties':props(z.get('properties',{}))} for z in run.get('tool',{}).get('driver',{}).get('rules',[])]}},'invocations':[{'executionSuccessful':x.get('executionSuccessful')} for x in run.get('invocations',[])],'results':[{'ruleId':x.get('ruleId'),'properties':props(x.get('properties',{})),'locations':[{'physicalLocation':{'artifactLocation':{'uri':loc.get('physicalLocation',{}).get('artifactLocation',{}).get('uri','')},'region':{'startLine':loc.get('physicalLocation',{}).get('region',{}).get('startLine')}}} for loc in x.get('locations',[])]} for x in run.get('results',[])]} for run in raw['runs']]}
            class NoRedirect(urllib.request.HTTPRedirectHandler):
                def redirect_request(self,*args,**kwargs): return None
            req=urllib.request.Request(url+'/api/scans',data=json.dumps(d).encode(),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
            with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect).open(req,timeout=30) as resp: remote=json.load(resp)['gate']
            if remote['decision']=='BLOCK': gate=remote
            elif remote['decision']!='UNVERIFIED': raise ValueError('Unexpected remote decision')
        gate=advisory_gate(gate,'local-cli')
        print(json.dumps(gate,indent=2)); return 1 if gate['decision']=='BLOCK' else (0 if a.allow_unverified_local and not a.publish else 2)
    except Exception as e:
        print('Gate error: '+type(e).__name__,file=sys.stderr); return 2
if __name__=='__main__': sys.exit(main())
