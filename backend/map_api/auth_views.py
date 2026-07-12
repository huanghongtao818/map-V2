from rest_framework import status, views
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.authtoken.models import Token
from django.contrib.auth import authenticate, login, logout
from django.core.cache import cache
from captcha.models import CaptchaStore
from captcha.helpers import captcha_image_url
from django.http import JsonResponse
from django.views.generic import TemplateView
from django.contrib.auth.models import User
import json

class CaptchaTestView(TemplateView):
    template_name = 'captcha_test.html'

class CaptchaView(views.APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        """获取验证码"""
        hashkey = CaptchaStore.generate_key()
        image_url = f'/api/captcha/image/{hashkey}/'
        return Response({
            'hashkey': hashkey,
            'image_url': image_url
        })

class VerifyCaptchaView(views.APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        """验证验证码"""
        try:
            data = json.loads(request.body) if isinstance(request.body, bytes) else request.data
            captcha_key = data.get('captcha_key')
            captcha_value = data.get('captcha_value')

            if not captcha_key or not captcha_value:
                return Response({
                    'error': '请输入验证码'
                }, status=status.HTTP_400_BAD_REQUEST)

            try:
                captcha = CaptchaStore.objects.get(hashkey=captcha_key)
                # 验证码是否正确
                if captcha.response == captcha_value.lower():
                    # 验证成功后删除验证码
                    captcha.delete()
                    return Response({
                        'message': '验证成功'
                    })
                else:
                    return Response({
                        'error': '验证码输入错误，请重新输入'
                    }, status=status.HTTP_400_BAD_REQUEST)
            except CaptchaStore.DoesNotExist:
                return Response({
                    'error': '验证码已过期，请重新获取'
                }, status=status.HTTP_400_BAD_REQUEST)
        except json.JSONDecodeError:
            return Response({
                'error': '无效的请求数据'
            }, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({
                'error': f'系统错误，请稍后重试'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class LoginView(views.APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        """用户登录"""
        data = request.data
        username = data.get('username')
        password = data.get('password')
        captcha_key = data.get('captcha_key')
        captcha_value = data.get('captcha_value')

        # 临时禁用验证码验证用于测试
        # TODO: 重新启用验证码
        pass
        # # 验证验证码
        # try:
        #     captcha = CaptchaStore.objects.get(hashkey=captcha_key)
        #     # 验证码是否正确
        #     if captcha.response != captcha_value.lower():
        #         return Response({
        #             'error': '验证码输入错误，请重新输入'
        #         }, status=status.HTTP_400_BAD_REQUEST)
        #     # 验证成功后删除验证码
        #     captcha.delete()
        # except CaptchaStore.DoesNotExist:
        #     return Response({
        #         'error': '验证码已过期，请重新获取'
        #     }, status=status.HTTP_400_BAD_REQUEST)

        # 先检查用户是否存在
        try:
            user = User.objects.get(username=username)
            # 用户存在，验证密码
            auth_user = authenticate(username=username, password=password)
            if auth_user is not None:
                login(request, auth_user)
                # 获取或创建 DRF Token（真实凭证，永不过期）
                token, _ = Token.objects.get_or_create(user=auth_user)
                return Response({
                    'data': {
                        'token': token.key,
                        'user': {
                            'id': auth_user.id,
                            'username': auth_user.username,
                            'email': auth_user.email,
                            'is_staff': auth_user.is_staff,
                            'created_at': auth_user.date_joined.isoformat(),
                            'last_login': auth_user.last_login.isoformat() if auth_user.last_login else None
                        }
                    }
                })
            else:
                # 用户存在但密码错误
                return Response({
                    'error': '密码错误，请重新输入'
                }, status=status.HTTP_401_UNAUTHORIZED)
        except User.DoesNotExist:
            # 用户不存在
            return Response({
                'error': '用户名不存在'
            }, status=status.HTTP_401_UNAUTHORIZED)

class RegisterView(views.APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        """用户注册"""
        data = request.data
        username = data.get('username', '').strip()
        email = data.get('email', '').strip()
        password = data.get('password', '')
        confirm_password = data.get('confirmPassword', '')

        # 基本校验
        if not username:
            return Response({'error': '请输入用户名'}, status=status.HTTP_400_BAD_REQUEST)
        if not email:
            return Response({'error': '请输入邮箱'}, status=status.HTTP_400_BAD_REQUEST)
        if not password:
            return Response({'error': '请输入密码'}, status=status.HTTP_400_BAD_REQUEST)

        # 用户名长度校验
        if len(username) < 3 or len(username) > 20:
            return Response({'error': '用户名长度需在3到20个字符之间'}, status=status.HTTP_400_BAD_REQUEST)

        # 密码长度校验
        if len(password) < 6 or len(password) > 20:
            return Response({'error': '密码长度需在6到20个字符之间'}, status=status.HTTP_400_BAD_REQUEST)

        # 密码一致性校验
        if password != confirm_password:
            return Response({'error': '两次输入的密码不一致'}, status=status.HTTP_400_BAD_REQUEST)

        # 用户名唯一性校验
        if User.objects.filter(username=username).exists():
            return Response({'error': '该用户名已被注册'}, status=status.HTTP_400_BAD_REQUEST)

        # 邮箱唯一性校验
        if User.objects.filter(email=email).exists():
            return Response({'error': '该邮箱已被注册'}, status=status.HTTP_400_BAD_REQUEST)

        # 创建用户
        user = User.objects.create_user(username=username, email=email, password=password)

        # 自动登录，返回 Token
        login(request, user)
        token, _ = Token.objects.get_or_create(user=user)

        return Response({
            'data': {
                'token': token.key,
                'user': {
                    'id': user.id,
                    'username': user.username,
                    'email': user.email,
                    'is_staff': user.is_staff,
                    'created_at': user.date_joined.isoformat(),
                    'last_login': user.last_login.isoformat() if user.last_login else None
                }
            }
        })


class LogoutView(views.APIView):
    def post(self, request):
        """用户退出"""
        # 删除用户的 Token（如果存在）
        if request.user.is_authenticated:
            try:
                request.user.auth_token.delete()
            except (AttributeError, Token.DoesNotExist):
                pass
        logout(request)
        return Response({
            'message': '退出成功'
        })

class UserProfileView(views.APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        """获取当前用户信息"""
        return Response({
            'user': {
                'id': request.user.id,
                'username': request.user.username,
                'email': request.user.email,
                'is_staff': request.user.is_staff,
                'created_at': request.user.date_joined.isoformat(),
                'last_login': request.user.last_login.isoformat() if request.user.last_login else None
            }
        })
