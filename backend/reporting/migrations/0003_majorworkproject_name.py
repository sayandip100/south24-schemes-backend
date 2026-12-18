from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("reporting", "0002_optimize_query_indexes")]
    operations = [
        migrations.AddField(
            model_name="majorworkproject",
            name="name",
            field=models.CharField(blank=True, default="", max_length=255),
        ),
    ]
