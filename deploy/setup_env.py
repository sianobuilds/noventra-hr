"""Run on the deployment host. Does not overwrite existing secrets."""
import os,re,secrets,sys
from pathlib import Path
if len(sys.argv)!=2 or not re.fullmatch(r'[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+',sys.argv[1]): raise SystemExit('Usage: python3 deploy/setup_env.py demo.example.com')
p=Path('.env'); domain=sys.argv[1]
values={'DEMO_DOMAIN':domain,'DEMO_ACCESS_USER':'reviewer','DEMO_ACCESS_PASSWORD':secrets.token_urlsafe(24),'DJANGO_SECRET_KEY':secrets.token_urlsafe(48),'POSTGRES_PASSWORD':secrets.token_urlsafe(30),'OPENAI_API_KEY':'','OPENAI_MODEL':'','OPENAI_EMBEDDING_MODEL':''}
fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
with os.fdopen(fd,'w') as f: f.write('\n'.join(k+'='+v for k,v in values.items())+'\n')
print('Created private .env. Login: reviewer. Password is DEMO_ACCESS_PASSWORD in that file; do not commit it.')
