from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views
from . import auth_views
from . import api_views
from . import scan_views
from . import ai_chat_views
from . import ai_views
from . import ai_revalidate_views
from . import puzzle_views
from django.views.decorators.csrf import csrf_exempt
from captcha import urls as captcha_urls

# 创建路由器并注册视图集
router = DefaultRouter()

# 地图相关视图集
router.register(r'maps', views.HistoricalMapViewSet)
router.register(r'comments', views.MapCommentViewSet, basename='comment')
router.register(r'collections', views.MapCollectionViewSet, basename='collection')
router.register(r'history', views.MapViewHistoryViewSet, basename='history')

# 分类相关视图集
router.register(r'periods', views.HistoricalPeriodViewSet)
router.register(r'regions', views.GeographicRegionViewSet)
router.register(r'types', views.MapTypeViewSet)
router.register(r'themes', views.MapThemeViewSet)
router.register(r'cartographers', views.CartographerViewSet)
router.register(r'languages', views.MapLanguageViewSet)
router.register(r'projections', views.ProjectionTypeViewSet)
router.register(r'scales', views.ScaleLevelViewSet)

# 扫描任务相关视图集
router.register(r'scan/tasks', scan_views.MapScanTaskViewSet, basename='scan-task')
router.register(r'scan/items', scan_views.MapScanItemViewSet, basename='scan-item')

urlpatterns = [
    # 认证相关的URL
    path('auth/captcha/', csrf_exempt(auth_views.CaptchaView.as_view()), name='captcha'),
    path('auth/verify-captcha/', csrf_exempt(auth_views.VerifyCaptchaView.as_view()), name='verify-captcha'),
    path('auth/login/', csrf_exempt(auth_views.LoginView.as_view()), name='login'),
    path('auth/register/', csrf_exempt(auth_views.RegisterView.as_view()), name='register'),
    path('auth/logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('auth/user/', auth_views.UserProfileView.as_view(), name='user-profile'),

    # 验证码测试页面
    path('auth/captcha-test/', auth_views.CaptchaTestView.as_view(), name='captcha-test'),

    # 验证码图片URL
    path('captcha/', include(captcha_urls)),

    # 地图评论相关的URL（放在 router 之前，避免被 maps/<pk>/ 捕获）
    path('maps/<int:map_id>/comments/', views.MapCommentViewSet.as_view({
        'get': 'list',
        'post': 'create'
    }), name='map-comments'),
    path('maps/<int:map_id>/comments/<int:pk>/', views.MapCommentViewSet.as_view({
        'get': 'retrieve',
        'put': 'update',
        'patch': 'partial_update',
        'delete': 'destroy'
    }), name='map-comment-detail'),

    # 地图导入相关的URL（放在 router 之前，避免被 maps/<pk>/ 捕获）
    path('maps/import/', api_views.import_maps, name='import-maps'),
    path('maps/parse-word/', api_views.parse_word_content, name='parse-word'),
    path('maps/import/template/', api_views.get_import_template, name='import-template'),
    path('maps/import/status/', api_views.import_status, name='import-status'),

    # AI讲解员相关URL
    path('maps/<int:map_id>/ai-chat/', ai_chat_views.ai_chat, name='ai-chat'),
    path('maps/<int:map_id>/ai-chat/stream/', ai_chat_views.ai_chat_stream, name='ai-chat-stream'),
    path('maps/<int:map_id>/ai-chat/intro/', ai_chat_views.ai_chat_intro, name='ai-chat-intro'),

    # AI重新识别相关URL
    path('maps/<int:map_id>/ai-revalidate/', ai_revalidate_views.ai_revalidate_map, name='ai-revalidate'),
    path('maps/<int:map_id>/ai-revalidate-page/<int:page_number>/', ai_revalidate_views.ai_revalidate_page, name='ai-revalidate-page'),
    path('maps/<int:map_id>/ai-apply/', ai_revalidate_views.ai_apply_revalidation, name='ai-apply'),
    path('maps/<int:map_id>/ai-history/', ai_revalidate_views.ai_revalidate_history, name='ai-history'),
    path('maps/<int:map_id>/ai-pending-check/', ai_revalidate_views.ai_pending_check, name='ai-pending-check'),
    path('maps/<int:map_id>/ai-silent-check/', ai_revalidate_views.ai_silent_check, name='ai-silent-check'),

    # AI识别并另存为新记录（管理员，多图分离）
    path('maps/<int:map_id>/images/<int:page_number>/ai-revalidate-and-detach/', ai_revalidate_views.ai_revalidate_and_detach, name='ai-revalidate-and-detach'),

    # 图片旋转相关URL
    path('maps/<int:map_id>/images/<int:page_number>/rotate/', views.map_image_rotate, name='map-image-rotate'),

    # 拼图会话相关URL
    path('maps/<int:map_id>/puzzle/', puzzle_views.puzzle_session_list_create, name='puzzle-session-list-create'),
    path('puzzle/<int:session_id>/', puzzle_views.puzzle_session_detail, name='puzzle-session-detail'),
    path('puzzle/<int:session_id>/export/', puzzle_views.puzzle_session_export, name='puzzle-session-export'),

    # AI识别相关URL
    path('ai/upload/', ai_views.ai_upload_images, name='ai-upload'),
    path('ai/recognize/', ai_views.ai_recognize_maps, name='ai-recognize'),
    path('ai/status/<str:task_id>/', ai_views.ai_recognition_status, name='ai-recognition-status'),
    path('ai/results/<str:task_id>/', ai_views.ai_recognition_results, name='ai-recognition-results'),
    path('ai/retry/', ai_views.ai_single_retry, name='ai-single-retry'),
    path('ai/check-duplicates/', ai_views.ai_check_duplicates, name='ai-check-duplicates'),
    path('ai/confirm/', ai_views.ai_batch_confirm, name='ai-batch-confirm'),
    path('ai/categories/', ai_views.ai_get_categories, name='ai-get-categories'),
    path('ai/upload-recognize/', ai_views.ai_upload_and_recognize, name='ai-upload-recognize'),
    path('ai/confirm-update/', ai_views.ai_confirm_update, name='ai-confirm-update'),

    # Router 注册放在最后（maps/<pk>/ 会匹配很多路径，必须放最后）
    path('', include(router.urls)),
]
