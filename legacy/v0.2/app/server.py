"""Local pilot server. No repository execution, cloud credentials, or outbound scanner calls."""
import base64, hmac, json, os, sqlite3, uuid, re, hashlib, secrets, threading, time
from contextlib import contextmanager
from collections import deque
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from app.normalize import bundle, MODULES, SEVERITIES

ROOT=Path(__file__).resolve().parent
DB=os.environ.get('APPSEC_DB','data/appsec.db')
TENANTS={}
REQUIRED_DEFAULT=['SAST','SCA','IAC','SECRETS']

def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')
@contextmanager
def db():
    conn = sqlite3.connect(DB, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    try:
        with conn:
            yield conn
    finally:
        conn.close()

def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()

MAX_BODY = 2_000_000
MAX_PROJECTS = 100
MAX_SCANS = 100
MAX_TENANT_SCANS = 500
AUTH_LOCK = threading.Lock()
AUTH_FAILURES = deque(maxlen=60)

def auth_limited():
    with AUTH_LOCK:
        while AUTH_FAILURES and AUTH_FAILURES[0] <= time.monotonic() - 60:
            AUTH_FAILURES.popleft()
        return len(AUTH_FAILURES) >= 60

def auth_failed():
    with AUTH_LOCK:
        AUTH_FAILURES.append(time.monotonic())

class BoundedServer(ThreadingHTTPServer):
    daemon_threads = True
    slots = threading.BoundedSemaphore(12)
    def get_request(self):
        sock, address = super().get_request()
        sock.settimeout(10)
        return sock, address
    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise
    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

def strict_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('Duplicate JSON key')
            result[key] = value
        return result
    def reject_constant(value):
        raise ValueError('Non-finite JSON number')
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=reject_constant)


def init():
    Path(DB).parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    if not Path(DB).exists():
        try:
            fd=os.open(DB,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600); os.close(fd)
        except FileExistsError: pass
    with db() as c:
        c.executescript('''PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, tenant TEXT NOT NULL, name TEXT NOT NULL, required TEXT NOT NULL, threshold TEXT NOT NULL, created TEXT NOT NULL, UNIQUE(tenant,name));
        CREATE TABLE IF NOT EXISTS scans(id TEXT PRIMARY KEY, tenant TEXT NOT NULL, project TEXT NOT NULL REFERENCES projects(id), revision TEXT NOT NULL, created TEXT NOT NULL, completed TEXT NOT NULL, gate TEXT NOT NULL, findings TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS project_tokens(project TEXT PRIMARY KEY REFERENCES projects(id), tenant TEXT NOT NULL, token_hash TEXT UNIQUE NOT NULL);
        CREATE INDEX IF NOT EXISTS scans_tenant ON scans(tenant,project,created);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, tenant TEXT NOT NULL, created TEXT NOT NULL, action TEXT NOT NULL, resource TEXT NOT NULL);
        ''')

def advisory_gate(gate, source='legacy-import'):
    result = gate.get('policy_result',gate['decision'])
    return dict(gate, policy_result=result, decision='BLOCK' if result=='BLOCK' else 'UNVERIFIED', verified=False, merge_authorized=False, source=gate.get('source',source))

def audit(c,t,action,resource): c.execute('INSERT INTO audit(tenant,created,action,resource) VALUES(?,?,?,?)',(t,now(),action,resource))
def projectrow(c,t,p):
    row=c.execute('SELECT * FROM projects WHERE tenant=? AND id=?',(t,p)).fetchone()
    if not row: raise LookupError('Project not found')
    return dict(row)|{'required':json.loads(row['required'])}

def load_tenants():
    global TENANTS
    raw=os.environ.get('APPSEC_TENANTS')
    if not raw: raise SystemExit('Set APPSEC_TENANTS JSON (see README). No default password.')
    TENANTS=json.loads(raw)
    if not isinstance(TENANTS,dict) or not TENANTS: raise SystemExit('At least one tenant required')
    used=set()
    for t,c in TENANTS.items():
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}',t): raise SystemExit('Invalid tenant id')
        if not isinstance(c,dict): raise SystemExit('Invalid tenant credentials')
        for field in ('password',):
            secret=c.get(field,'')
            if not isinstance(secret,str) or len(secret)<24 or secret in used: raise SystemExit('Use unique credentials of at least 24 characters')
            used.add(secret)

class Handler(BaseHTTPRequestHandler):
    server_version='AppSecPilot'
    sys_version=''
    def setup(self):
        super().setup()
        self.connection.settimeout(10)
    def log_message(self,fmt,*args): pass # avoid request paths and credentials in default logs
    def respond(self,status,body,typ='application/json',challenge=False):
        if not isinstance(body,bytes): body=json.dumps(body,ensure_ascii=True).encode()
        self.send_response(status); self.send_header('Content-Type',typ); self.send_header('Content-Length',str(len(body)))
        self.send_header('Referrer-Policy','no-referrer'); self.send_header('Permissions-Policy','camera=(), microphone=(), geolocation=()'); self.send_header('Cross-Origin-Resource-Policy','same-origin'); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if challenge: self.send_header('WWW-Authenticate','Basic realm="AppSec pilot"')
        self.end_headers()
        try: self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, TimeoutError): pass
    def auth(self):
        self.ci_project=None
        if len(self.headers.get_all('Authorization',[]))!=1: return None,None
        auth=self.headers.get('Authorization','')
        if len(auth)>4096: return None,None
        if auth.startswith('Basic '):
            try: t,p=base64.b64decode(auth[6:],validate=True).decode().split(':',1)
            except (ValueError,UnicodeError): return None,None
            if t in TENANTS and hmac.compare_digest(p.encode(),TENANTS[t]['password'].encode()): return t,'admin'
        if auth.startswith('Bearer ') and re.fullmatch(r'[A-Za-z0-9_-]{43}',auth[7:]):
            with db() as c:
                row=c.execute('SELECT tenant,project FROM project_tokens WHERE token_hash=?',(digest(auth[7:]),)).fetchone()
            if row and row['tenant'] in TENANTS:
                self.ci_project=row['project']; return row['tenant'],'ci'
        return None,None
    def body(self):
        if self.headers.get('Content-Type','').split(';')[0]!='application/json': raise ValueError('JSON required')
        lengths=self.headers.get_all('Content-Length',[])
        if self.headers.get('Transfer-Encoding') or len(lengths)!=1 or not re.fullmatch(r'[0-9]{1,8}',lengths[0]): raise ValueError('Invalid framing')
        n=int(lengths[0])
        if not 0<n<=MAX_BODY: raise ValueError('Invalid request size')
        raw=self.rfile.read(n)
        if len(raw)!=n: raise ValueError('Incomplete request')
        data=strict_json(raw)
        if not isinstance(data,dict): raise ValueError('JSON object required')
        return data
    def do_GET(self): self.dispatch('GET')
    def do_POST(self): self.dispatch('POST')
    def dispatch(self,method):
        self.connection.settimeout(10)
        try:
            host=self.headers.get('Host','')
            if len(self.headers.get_all('Host',[]))!=1 or host not in {f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}', '127.0.0.1:8080','localhost:8080'}: return self.respond(403,{'error':'Host rejected'})
            if not self.path.startswith('/') or self.path.startswith('//') or len(self.path)>2048: return self.respond(400,{'error':'Invalid path'})
            path=urlsplit(self.path).path
            if path=='/health' and method=='GET': return self.respond(200,{'status':'ok'})
            t,role=self.auth()
            if not t:
                if auth_limited(): return self.respond(429,{'error':'Authentication temporarily limited'})
                # Browser's initial Basic challenge is not a failed credential.
                if self.headers.get('Authorization'): auth_failed()
                return self.respond(401,{'error':'Authentication required'},challenge=not path.startswith('/api/'))
            if role=='ci' and not (method=='POST' and path=='/api/scans'): return self.respond(403,{'error':'CI token is ingestion-only'})
            if method=='GET' and path in ('/','/ui.js','/style.css'):
                name,typ={'/':('index.html','text/html; charset=utf-8'),'/ui.js':('ui.js','text/javascript; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8')}[path]
                return self.respond(200,(ROOT/name).read_bytes(),typ)
            if method=='POST' and role=='admin':
                expected='http://'+host
                if self.headers.get('Origin')!=expected or self.headers.get('Sec-Fetch-Site') not in (None,'same-origin'): return self.respond(403,{'error':'Origin rejected'})
            with db() as c:
                if path=='/api/projects' and method=='GET':
                    return self.respond(200,[dict(r)|{'required':json.loads(r['required'])} for r in c.execute('SELECT * FROM projects WHERE tenant=? ORDER BY name',(t,))])
                if path=='/api/projects' and method=='POST':
                    d=self.body(); name=d.get('name'); required=d.get('required',REQUIRED_DEFAULT); threshold=d.get('threshold','CRITICAL')
                    if not isinstance(name,str) or not 1<=len(name.strip())<=100 or not isinstance(required,list) or not required or any(m not in MODULES for m in required) or threshold not in SEVERITIES[:4]: raise ValueError('Invalid project policy')
                    c.execute('BEGIN IMMEDIATE')
                    if c.execute('SELECT COUNT(*) FROM projects WHERE tenant=?',(t,)).fetchone()[0]>=MAX_PROJECTS: return self.respond(429,{'error':'Project quota reached'})
                    p=uuid.uuid4().hex; c.execute('INSERT INTO projects VALUES(?,?,?,?,?,?)',(p,t,name.strip(),json.dumps(sorted(set(required))),threshold,now())); audit(c,t,'project.created',p); c.commit(); return self.respond(201,{'id':p})
                if re.fullmatch(r'/api/projects/[0-9a-f]{32}/token',path) and method=='POST':
                    self.body(); p=projectrow(c,t,path.split('/')[3]); token=secrets.token_urlsafe(32)
                    c.execute('INSERT INTO project_tokens VALUES(?,?,?) ON CONFLICT(project) DO UPDATE SET token_hash=excluded.token_hash',(p['id'],t,digest(token))); audit(c,t,'token.rotated',p['id']); c.commit()
                    return self.respond(201,{'token':token})
                if path=='/api/scans' and method=='POST':
                    d=self.body(); p=projectrow(c,t,d.get('project')); revision=d.get('revision','')
                    if role=='ci' and self.ci_project!=p['id']: return self.respond(403,{'error':'Project scope rejected'})
                    if role=='ci' and not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}',str(revision)): raise ValueError('Immutable commit SHA required')
                    if not isinstance(revision,str) or not re.fullmatch(r'[A-Za-z0-9._/-]{1,100}',revision): raise ValueError('Invalid revision')
                    fs,completed,gate=bundle(d,p['required'],p['threshold']); sid=uuid.uuid4().hex
                    gate=advisory_gate(gate, 'runner-unattested' if role=='ci' else 'manual')
                    c.execute('BEGIN IMMEDIATE')
                    if role=='ci' and not c.execute('SELECT 1 FROM project_tokens WHERE project=? AND token_hash=?',(p['id'],digest(self.headers['Authorization'][7:]))).fetchone(): return self.respond(403,{'error':'Credential revoked'})
                    if c.execute('SELECT COUNT(*) FROM scans WHERE tenant=?',(t,)).fetchone()[0]>=MAX_TENANT_SCANS: return self.respond(429,{'error':'Workspace scan quota reached'})
                    if c.execute('SELECT COUNT(*) FROM scans WHERE tenant=? AND project=?',(t,p['id'])).fetchone()[0]>=MAX_SCANS: return self.respond(429,{'error':'Scan quota reached'})
                    c.execute('INSERT INTO scans VALUES(?,?,?,?,?,?,?,?)',(sid,t,p['id'],revision,now(),json.dumps(completed),json.dumps(gate),json.dumps(fs))); audit(c,t,'scan.ingested',sid); c.commit(); return self.respond(201,{'id':sid,'gate':gate,'count':len(fs)})
                if path=='/api/scans' and method=='GET':
                    q=parse_qs(urlsplit(self.path).query); p=q.get('project',[''])[0]; projectrow(c,t,p)
                    rows=c.execute('SELECT id,revision,created,completed,gate FROM scans WHERE tenant=? AND project=? ORDER BY rowid DESC LIMIT 100',(t,p))
                    return self.respond(200,[dict(r)|{'completed':json.loads(r['completed']),'gate':advisory_gate(json.loads(r['gate']))} for r in rows])
                if re.fullmatch(r'/api/scans/[0-9a-f]{32}',path) and method=='GET':
                    sid=path.split('/')[-1]; r=c.execute('SELECT * FROM scans WHERE tenant=? AND id=?',(t,sid)).fetchone()
                    if not r: raise LookupError('Scan not found')
                    return self.respond(200,dict(r)|{'completed':json.loads(r['completed']),'gate':advisory_gate(json.loads(r['gate'])),'findings':json.loads(r['findings'])})
                if path=='/api/weekly' and method=='GET':
                    since=(datetime.now(timezone.utc)-timedelta(days=7)).isoformat(timespec='seconds')
                    rows=c.execute('SELECT gate FROM scans WHERE tenant=? AND created>=?',(t,since)); totals={s:0 for s in SEVERITIES}; scans=blocked=0
                    for r in rows:
                        scans+=1; blocked+=json.loads(r['gate'])['decision']=='BLOCK'
                    latest=c.execute('SELECT findings FROM scans WHERE rowid IN (SELECT MAX(rowid) FROM scans WHERE tenant=? AND created>=? GROUP BY project)',(t,since))
                    projects_scanned=0
                    for r in latest:
                        projects_scanned+=1
                        for f in json.loads(r['findings']): totals[f['severity']]+=1
                    return self.respond(200,{'since':since,'scans':scans,'blocked_scans':blocked,'projects_scanned':projects_scanned,'latest_findings_in_scanned_projects':totals})
                if path=='/api/audit' and method=='GET': return self.respond(200,[dict(r) for r in c.execute('SELECT created,action,resource FROM audit WHERE tenant=? ORDER BY id DESC LIMIT 100',(t,))])
            return self.respond(404,{'error':'Not found'})
        except LookupError: return self.respond(404,{'error':'Not found'})
        except sqlite3.IntegrityError: return self.respond(409,{'error':'Duplicate or invalid resource'})
        except (ValueError,TypeError,AttributeError,KeyError,OverflowError,RecursionError,TimeoutError): return self.respond(400,{'error':'Invalid report or request'})
        except Exception: return self.respond(500,{'error':'Internal error'})

if __name__=='__main__':
    load_tenants(); init(); host=os.environ.get('APPSEC_HOST','127.0.0.1'); port=int(os.environ.get('APPSEC_PORT','8080'))
    if host not in ('127.0.0.1','0.0.0.0') or (host=='0.0.0.0' and os.environ.get('APPSEC_CONTAINER_LOCAL')!='1'): raise SystemExit('Local-only deployment required')
    print(f'AppSec pilot on http://{host}:{port}',flush=True); BoundedServer((host,port),Handler).serve_forever()
