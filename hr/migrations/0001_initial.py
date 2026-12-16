from django.db import migrations
from core import SCHEMA,init
from hr.views import Adapter
def forward(apps,schema_editor):
 with schema_editor.connection.cursor() as c: init(Adapter(c))
class Migration(migrations.Migration):
 initial=True
 dependencies=[]
 operations=[migrations.RunPython(forward,migrations.RunPython.noop)]
