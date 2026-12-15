"""Generate local credentials once, then start the pilot using the existing file."""
import argparse,json,os,secrets
from pathlib import Path

def main():
    p=argparse.ArgumentParser();p.add_argument('--serve',action='store_true');a=p.parse_args();f=Path('.env')
    if not f.exists():
        data={'demo':{'password':secrets.token_urlsafe(32)}}
        fd=os.open(f,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w') as out:out.write("APPSEC_TENANTS='"+json.dumps(data,separators=(',',':'))+"'\n")
        print('User: demo\nPassword: '+data['demo']['password']+'\nCredentials saved in .env; never commit.')
    else:print('Using existing .env (credentials unchanged).')
    if a.serve:
        for line in f.read_text().splitlines():
            if line.startswith('APPSEC_TENANTS='):os.environ['APPSEC_TENANTS']=line.split('=',1)[1].strip().strip("'")
        from app import server
        server.load_tenants();server.init();print('http://127.0.0.1:8080',flush=True);server.BoundedServer(('127.0.0.1',8080),server.Handler).serve_forever()
if __name__=='__main__':main()
