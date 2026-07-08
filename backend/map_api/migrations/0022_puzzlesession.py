# Generated manually for PuzzleSession model

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('map_api', '0021_mapimage_rotation'),
    ]

    operations = [
        migrations.CreateModel(
            name='PuzzleSession',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(blank=True, default='', max_length=200, verbose_name='会话名称')),
                ('state', models.JSONField(default=dict, help_text='每张碎片的位置/旋转/层级状态', verbose_name='拼图状态')),
                ('canvas_width', models.IntegerField(default=5000, verbose_name='画布宽度')),
                ('canvas_height', models.IntegerField(default=5000, verbose_name='画布高度')),
                ('is_completed', models.BooleanField(default=False, verbose_name='已完成')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='创建时间')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='更新时间')),
                ('map', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='puzzle_sessions', to='map_api.historicalmap', verbose_name='关联地图')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='puzzle_sessions', to='auth.user', verbose_name='用户')),
            ],
            options={
                'verbose_name': '拼图会话',
                'verbose_name_plural': '拼图会话',
                'ordering': ['-updated_at'],
            },
        ),
        migrations.AddIndex(
            model_name='puzzlesession',
            index=models.Index(fields=['map', 'user'], name='map_api_puzzl_map_id_XXXXXX_idx'),
        ),
    ]
