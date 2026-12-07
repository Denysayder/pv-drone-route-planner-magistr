from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('core', '0006_planning_workflow')]
    operations = [migrations.AddField(
        model_name='plant', name='active', field=models.BooleanField(default=True),
    )]
