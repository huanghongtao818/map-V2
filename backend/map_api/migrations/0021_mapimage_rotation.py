# Generated manually — add rotation field to MapImage

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('map_api', '0020_historicalmap_ai_recognition_depth_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='mapimage',
            name='rotation',
            field=models.IntegerField(default=0, help_text='图片旋转角度：0/90/180/270，正值为顺时针', verbose_name='旋转角度'),
        ),
    ]
