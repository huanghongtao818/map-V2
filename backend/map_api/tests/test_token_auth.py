"""
Token 认证测试

测试 DRF TokenAuthentication 切换后：
- 登录返回真实 token
- 带 token 调 /api/auth/user/ 返回 200
- 不带 token 返回 401
- 登出后 token 失效
- 错误密码不返回 token
"""
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework.authtoken.models import Token


class TokenAuthTestCase(TestCase):
    """Token 认证测试"""

    def setUp(self):
        self.username = 'testuser'
        self.password = 'testpass123'
        self.user = User.objects.create_user(
            username=self.username,
            password=self.password,
            email='test@test.com',
        )
        self.client = APIClient()

    def test_login_returns_real_token(self):
        """登录响应 token 应为 40 位真实字符串，非 'session_auth'"""
        response = self.client.post('/api/auth/login/', {
            'username': self.username,
            'password': self.password,
        }, format='json')

        self.assertEqual(response.status_code, 200)
        data = response.json()['data']
        token = data['token']

        # 不是占位符
        self.assertNotEqual(token, 'session_auth')
        # DRF Token 默认 40 位
        self.assertEqual(len(token), 40)
        # DB 里确实有这条 Token 记录
        self.assertTrue(Token.objects.filter(key=token, user=self.user).exists())

    def test_user_profile_with_valid_token(self):
        """带有效 token 调 /api/auth/user/ → 200"""
        token, _ = Token.objects.get_or_create(user=self.user)
        response = self.client.get(
            '/api/auth/user/',
            HTTP_AUTHORIZATION=f'Token {token.key}',
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()['user']
        self.assertEqual(data['username'], self.username)

    def test_user_profile_without_token_returns_401(self):
        """不带 token 调 /api/auth/user/ → 401"""
        response = self.client.get('/api/auth/user/')
        self.assertEqual(response.status_code, 401)

    def test_logout_invalidates_token(self):
        """登出后原 token 失效"""
        token, _ = Token.objects.get_or_create(user=self.user)
        # 用 token 登出
        response = self.client.post(
            '/api/auth/logout/',
            HTTP_AUTHORIZATION=f'Token {token.key}',
        )
        self.assertEqual(response.status_code, 200)

        # 登出后 token 应被删除
        self.assertFalse(Token.objects.filter(key=token.key).exists())

        # 再用原 token 调 user → 401
        response = self.client.get(
            '/api/auth/user/',
            HTTP_AUTHORIZATION=f'Token {token.key}',
        )
        self.assertEqual(response.status_code, 401)

    def test_wrong_password_no_token(self):
        """密码错误 → 401，不返回 token"""
        response = self.client.post('/api/auth/login/', {
            'username': self.username,
            'password': 'wrong_password',
        }, format='json')

        self.assertEqual(response.status_code, 401)
        # 响应不含 token
        body = response.json()
        self.assertNotIn('data', body)
