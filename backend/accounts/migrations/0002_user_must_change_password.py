from django.db import migrations, models


def require_existing_officers_to_change_password(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    User.objects.using(schema_editor.connection.alias).filter(role="USER").update(must_change_password=True)


class Migration(migrations.Migration):
    dependencies = [("accounts", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="user",
            name="must_change_password",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(require_existing_officers_to_change_password, migrations.RunPython.noop),
    ]
