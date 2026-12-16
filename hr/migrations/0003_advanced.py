from django.db import migrations
from advanced import init10
from hr.views import Adapter

def forward(apps,schema_editor):
 with schema_editor.connection.cursor() as cursor: init10(Adapter(cursor))
class Migration(migrations.Migration):
 dependencies=[('hr','0002_enterprise')]
 operations=[migrations.RunPython(forward,migrations.RunPython.noop)]
