from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("pages", "0017_recruiter_submission_credit_lot")]

    operations = [
        migrations.AddField(model_name="recruiterassessment", name=name, field=models.BooleanField(default=True))
        for name in ("monitor_focus", "use_fullscreen", "restrict_clipboard")
    ]
