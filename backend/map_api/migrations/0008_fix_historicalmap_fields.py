# Generated manually to fix NOT NULL constraint issues

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("map_api", "0007_merge_20260408_0747"),
    ]

    operations = [
        migrations.AlterField(
            model_name="historicalmap",
            name="error_message",
            field=models.TextField(blank=True, null=True, verbose_name="错误信息"),
        ),
        migrations.AlterField(
            model_name="historicalmap",
            name="preview_path",
            field=models.CharField(blank=True, max_length=500, null=True, verbose_name="预览图路径"),
        ),
    ]
