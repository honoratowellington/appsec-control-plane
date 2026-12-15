import base64
import json
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
from pathlib import Path
from app.normalize import bundle, finding
from app import server

ROOT = Path(__file__).resolve().parents[1]

def fixture(name):
    return json.loads((ROOT/'examples'/f'{name}.json').read_text())

class PolicyTests(unittest.TestCase):
    def evaluate(self, name):
        return bundle(fixture(name), server.REQUIRED_DEFAULT, 'CRITICAL')
    def test_critical(self):
        fs, _, gate = self.evaluate('block')
        self.assertEqual(gate['decision'],'BLOCK')
        self.assertEqual(gate['blocking'],1)
        self.assertNotIn('SYNTHETIC-NOT-A-REAL-SECRET',json.dumps(fs))
        self.assertEqual(fs[0]['cve'],['CVE-2099-12345'])
    def test_pass_policy_only(self):
        self.assertEqual(self.evaluate('pass')[2]['decision'],'PASS')
    def test_incomplete(self):
        self.assertEqual(self.evaluate('incomplete')[2]['missing'],['SAST'])
    def test_unknown(self):
        d=fixture('block');d['reports'][0]['data']['Results'][0]['Vulnerabilities'][0]['Severity']='garbage'
        self.assertEqual(bundle(d,server.REQUIRED_DEFAULT,'CRITICAL')[2]['blocking'],1)
    def test_failed_sarif(self):
        d=fixture('pass');d['reports'][1]['data']['runs'][0]['invocations']=[{'executionSuccessful':False}]
        self.assertRaises(ValueError,bundle,d,server.REQUIRED_DEFAULT,'CRITICAL')
    def test_false_module(self):
        d=fixture('pass');d['reports'][0]['completed'].append('SAST')
        self.assertRaises(ValueError,bundle,d,server.REQUIRED_DEFAULT,'CRITICAL')
    def test_dedup_keeps_higher(self):
        d=fixture('block');items=d['reports'][0]['data']['Results'][0]['Vulnerabilities'];items.append(items[0]|{'Severity':'LOW'})
        fs,_,_=bundle(d,server.REQUIRED_DEFAULT,'CRITICAL');self.assertEqual(len(fs),3);self.assertEqual(fs[0]['severity'],'CRITICAL')
    def test_truncated_fingerprint_distinct(self):
        a=finding('SAST','tool','rule','HIGH','a'*250+'1');b=finding('SAST','tool','rule','HIGH','a'*250+'2')
        self.assertNotEqual(a['fingerprint'],b['fingerprint'])
    def test_invalid_sarif_missing_results(self):
        d=fixture('pass');del d['reports'][1]['data']['runs'][0]['results']
        self.assertRaises(ValueError,bundle,d,server.REQUIRED_DEFAULT,'CRITICAL')
    def test_invalid_trivy_section(self):
        d=fixture('pass');d['reports'][0]['data']['Results']=[{'Vulnerabilities':{}}]
        self.assertRaises(ValueError,bundle,d,server.REQUIRED_DEFAULT,'CRITICAL')
    def test_unsupported_schema_version(self):
        d=fixture('pass');d['reports'][0]['data']['SchemaVersion']=99
        self.assertRaises(ValueError,bundle,d,server.REQUIRED_DEFAULT,'CRITICAL')
    def test_unknown_iac_status(self):
        d=fixture('block');d['reports'][0]['data']['Results'][1]['Misconfigurations'][0]['Status']='ERROR'
        self.assertRaises(ValueError,bundle,d,server.REQUIRED_DEFAULT,'CRITICAL')
    def test_cli_exit_codes(self):
        for name,args,expected in [('pass',[],2),('pass',['--allow-unverified-local'],0),('block',[],1),('incomplete',[],1)]:
            with self.subTest(name=name,args=args):
                proc=subprocess.run([sys.executable,'-m','app.ci',f'examples/{name}.json',*args],cwd=ROOT,capture_output=True,text=True)
                self.assertEqual(proc.returncode,expected,proc.stderr)
                self.assertFalse(json.loads(proc.stdout)['merge_authorized'])

class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();server.DB=self.tmp.name+'/db.sqlite';server.AUTH_FAILURES.clear()
        server.TENANTS={'alpha':{'password':'a'*32},'beta':{'password':'b'*32}};server.init()
        self.s=server.BoundedServer(('127.0.0.1',0),server.Handler)
        self.thread=threading.Thread(target=self.s.serve_forever,daemon=True);self.thread.start();self.url='http://127.0.0.1:'+str(self.s.server_port)
    def tearDown(self):
        self.s.shutdown();self.s.server_close();self.thread.join();self.tmp.cleanup()
    def req(self,path,tenant='alpha',data=None,token=None,origin='same',raw=None,headers=None):
        h={'Content-Type':'application/json'}
        if token:h['Authorization']='Bearer '+token
        elif tenant:h['Authorization']='Basic '+base64.b64encode((tenant+':'+tenant[0]*32).encode()).decode()
        if origin:h['Origin']=self.url if origin=='same' else origin
        h.update(headers or {})
        req=urllib.request.Request(self.url+path,data=raw if raw is not None else (None if data is None else json.dumps(data).encode()),headers=h)
        try:
            with urllib.request.urlopen(req,timeout=5) as r:return r.status,json.load(r)
        except urllib.error.HTTPError as r:return r.code,json.load(r)
    def project(self,name='private',tenant='alpha'):
        code,p=self.req('/api/projects',tenant=tenant,data={'name':name});self.assertEqual(code,201);return p['id']
    def token(self,pid,tenant='alpha'):
        code,t=self.req(f'/api/projects/{pid}/token',tenant=tenant,data={});self.assertEqual(code,201);return t['token']
    def test_isolation_and_audit(self):
        pid=self.project();token=self.token(pid);d=fixture('block')|{'project':pid,'revision':'a'*40}
        status,s=self.req('/api/scans',data=d,token=token);self.assertEqual(status,201);self.assertEqual(s['gate']['decision'],'BLOCK');sid=s['id']
        self.assertEqual(self.req('/api/scans/'+sid,tenant='beta')[0],404)
        self.assertEqual(self.req('/api/scans?project='+pid,tenant='beta')[0],404)
        self.assertEqual(self.req('/api/projects',tenant='beta')[1],[])
        self.assertEqual(self.req('/api/projects',token=token)[0],403)
        self.assertEqual(self.req('/api/projects',tenant=None)[0],401)
        self.assertNotIn('SYNTHETIC-NOT-A-REAL-SECRET',json.dumps(self.req('/api/scans/'+sid)[1]))
        self.assertEqual(self.req('/api/weekly')[1]['blocked_scans'],1)
        self.assertGreaterEqual(len(self.req('/api/audit')[1]),3)
        self.assertEqual(self.req('/api/audit',tenant='beta')[1],[])
    def test_forged_empty_report_no_authority(self):
        pid=self.project();status,s=self.req('/api/scans',data=fixture('pass')|{'project':pid,'gate':{'merge_authorized':True}})
        self.assertEqual(status,201);self.assertEqual(s['gate']['decision'],'UNVERIFIED');self.assertEqual(s['gate']['policy_result'],'PASS');self.assertFalse(s['gate']['merge_authorized']);self.assertFalse(s['gate']['verified'])
    def test_token_scope_and_rotation(self):
        a=self.project('a');b=self.project('b');c=self.project('c','beta');old=self.token(a);new=self.token(a)
        d=fixture('pass')|{'project':a,'revision':'a'*40}
        self.assertEqual(self.req('/api/scans',data=d,token=old)[0],401)
        self.assertEqual(self.req('/api/scans',data=d|{'project':b},token=new)[0],403)
        self.assertEqual(self.req('/api/scans',data=d|{'project':c},token=new)[0],404)
        self.assertEqual(self.req('/api/scans',data=d|{'revision':'main'},token=new)[0],400)
        self.assertEqual(self.req('/api/scans',data=d,token=new)[0],201)
        self.assertEqual(self.req(f'/api/projects/{a}/token',tenant='beta',data={})[0],404)
        with server.db() as conn:self.assertNotIn(new,str([tuple(r) for r in conn.execute('SELECT * FROM project_tokens')]))
    def test_csrf_and_host(self):
        for origin in [None,'https://example.com']:
            self.assertEqual(self.req('/api/projects',data={'name':'csrf'},origin=origin)[0],403)
        self.assertEqual(self.req('/api/projects',data={'name':'csrf'},headers={'Sec-Fetch-Site':'cross-site'})[0],403)
        self.assertEqual(self.req('/api/projects',headers={'Host':'evil.example'})[0],403)
        self.assertEqual(self.req('/api/projects')[1],[])
    def test_parser_rejects_ambiguous_json(self):
        for raw in [b'{"name":"a","name":"b"}',b'{"name":NaN}',b'[]',b'{']:
            self.assertEqual(self.req('/api/projects',raw=raw)[0],400)
    def test_size_limit(self):
        old=server.MAX_BODY;server.MAX_BODY=64
        try:self.assertEqual(self.req('/api/projects',data={'name':'x'*80})[0],400)
        finally:server.MAX_BODY=old
    def test_quota(self):
        old=server.MAX_PROJECTS;server.MAX_PROJECTS=1
        try:self.project();self.assertEqual(self.req('/api/projects',data={'name':'second'})[0],429)
        finally:server.MAX_PROJECTS=old
    def test_security_headers(self):
        with urllib.request.urlopen(self.url+'/health') as r:
            self.assertIn("frame-ancestors 'none'",r.headers['Content-Security-Policy']);self.assertEqual(r.headers['Cache-Control'],'no-store');self.assertEqual(r.headers['Referrer-Policy'],'no-referrer')
    def test_sql_injection_as_data(self):
        name="x'); DROP TABLE projects;--";self.project(name);self.assertEqual(self.req('/api/projects')[1][0]['name'],name)
    def test_rate_limit(self):
        for _ in range(60):server.auth_failed()
        self.assertEqual(self.req('/api/projects',tenant=None)[0],429);self.assertEqual(self.req('/api/projects')[0],200)

if __name__=='__main__':unittest.main()
