"""
自定义认证类

解决 DRF SessionAuthentication 的 CSRF 检查问题：
DRF 的 SessionAuthentication.enforce_csrf() 会创建独立的 CSRF 检查，
不受 csrf_exempt 装饰器影响，导致已登录用户的 POST/PUT/DELETE 请求返回 403。

本项目使用 CORS 策略 + Vite 代理保证安全性，无需 DRF 层面的 CSRF 校验。
"""
from rest_framework.authentication import SessionAuthentication


class CsrfExemptSessionAuthentication(SessionAuthentication):
    """
    不强制 CSRF 校验的 Session 认证。
    保留 session 身份识别能力，但跳过 CSRF token 检查。
    """

    def enforce_csrf(self, request):
        return  # 跳过 CSRF 校验
