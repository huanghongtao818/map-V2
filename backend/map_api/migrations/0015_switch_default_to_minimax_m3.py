# Generated for model switch GLM-4.6V -> MiniMax-M3

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('map_api', '0014_add_ai_recognition_fields'),
    ]

    operations = [
        migrations.AlterField(
            model_name='historicalmap',
            name='ai_model_version',
            field=models.CharField(
                default='MiniMax-M3',
                help_text='最后一次识别使用的AI模型版本',
                max_length=50,
                verbose_name='AI模型版本',
            ),
        ),
        migrations.AlterField(
            model_name='airecognitionhistory',
            name='ai_model',
            field=models.CharField(
                help_text='使用的AI模型版本，如MiniMax-M3',
                max_length=50,
                verbose_name='AI模型',
            ),
        ),
    ]
