from django.db import migrations
from enterprise import init6
from hr.views import Adapter

def forward(apps,schema_editor):
 with schema_editor.connection.cursor() as cursor: init6(Adapter(cursor))
class Migration(migrations.Migration):
 dependencies=[('hr','0001_initial')]
 operations=[migrations.RunPython(forward,migrations.RunPython.noop)]
