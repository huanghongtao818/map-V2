from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import RedirectView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('map_api.urls')),  # 包含map_api的URLs
    path('api/captcha/', include('captcha.urls')),  # 验证码URLs，移到/api前缀下
    path('api-auth/', include('rest_framework.urls')),  # DRF的认证URLs
    path('favicon.ico', RedirectView.as_view(url='/static/favicon.ico')),  # favicon处理
]

# 开发环境下添加媒体文件和静态文件的URL配置
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
