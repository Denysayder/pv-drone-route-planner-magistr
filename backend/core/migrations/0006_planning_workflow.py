from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('core', '0005_job_error_message')]
    operations = [
        migrations.CreateModel(name='ForecastCache', fields=[
            ('key', models.CharField(max_length=64, primary_key=True, serialize=False)),
            ('payload', models.JSONField()), ('fetched_at', models.DateTimeField()),
        ]),
        migrations.RemoveConstraint(model_name='analysis', name='one_open_collection_per_owner_plant'),
        migrations.AddField(model_name='plant', name='mounting_settings', field=models.JSONField(blank=True, default=None, null=True)),
        migrations.AddField(model_name='plant', name='mounting_version', field=models.PositiveIntegerField(default=0)),
    ]
