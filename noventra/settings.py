import os
from pathlib import Path
BASE_DIR=Path(__file__).resolve().parent.parent
SECRET_KEY=os.getenv('DJANGO_SECRET_KEY','local-demo-not-production')
DEBUG=os.getenv('DJANGO_DEBUG','0')=='1'
ALLOWED_HOSTS=os.getenv('ALLOWED_HOSTS','localhost,127.0.0.1').split(',')
ROOT_URLCONF='noventra.urls'
INSTALLED_APPS=['hr']
MIDDLEWARE=['django.middleware.security.SecurityMiddleware','django.middleware.common.CommonMiddleware','hr.middleware.DemoAccessMiddleware']
DATABASES={'default':{'ENGINE':'django.db.backends.postgresql','NAME':os.getenv('POSTGRES_DB','noventra'),'USER':os.getenv('POSTGRES_USER','noventra'),'PASSWORD':os.getenv('POSTGRES_PASSWORD',''),'HOST':os.getenv('POSTGRES_HOST','db'),'PORT':os.getenv('POSTGRES_PORT','5432')}} if os.getenv('POSTGRES_HOST') else {'default':{'ENGINE':'django.db.backends.sqlite3','NAME':BASE_DIR/'django.sqlite3'}}
DEFAULT_AUTO_FIELD='django.db.models.BigAutoField'
DATA_UPLOAD_MAX_MEMORY_SIZE=300000

DATA_UPLOAD_MAX_MEMORY_SIZE = 6000000

if os.getenv("DEPLOYMENT")=="aws":
    SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO","https")
    SECURE_CONTENT_TYPE_NOSNIFF=True
