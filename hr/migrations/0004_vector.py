from django.db import migrations

def forward(apps,schema_editor):
    if schema_editor.connection.vendor!='postgresql': return
    with schema_editor.connection.cursor() as c:
        c.execute('CREATE EXTENSION IF NOT EXISTS vector')
        c.execute('CREATE TABLE IF NOT EXISTS rag_vector (id VARCHAR(64) PRIMARY KEY, embedding vector(256) NOT NULL)')
class Migration(migrations.Migration):
    dependencies=[('hr','0003_advanced')]
    operations=[migrations.RunPython(forward,migrations.RunPython.noop)]
