<template>
  <el-dialog
    v-model="dialogVisible"
    :title="isRegister ? '注册' : '登录'"
    width="420px"
    :close-on-click-modal="false"
    :before-close="handleClose"
  >
    <!-- 登录表单 -->
    <el-form
      v-if="!isRegister"
      ref="loginFormRef"
      :model="loginForm"
      :rules="loginRules"
      label-width="80px"
      @keyup.enter="handleLogin"
    >
      <el-form-item label="用户名" prop="username">
        <el-input
          v-model="loginForm.username"
          placeholder="请输入用户名"
          :prefix-icon="User"
        />
      </el-form-item>
      <el-form-item label="密码" prop="password">
        <el-input
          v-model="loginForm.password"
          type="password"
          placeholder="请输入密码"
          :prefix-icon="Lock"
          show-password
        />
      </el-form-item>
      <el-form-item label="验证码" prop="captcha">
        <div class="captcha-container">
          <el-input
            v-model="loginForm.captcha"
            placeholder="请输入验证码"
            :prefix-icon="Key"
          />
          <div class="captcha-image" @click="refreshCaptcha">
            <img v-if="captchaUrl" :src="captchaUrl" alt="验证码" />
            <el-icon v-else class="loading"><Loading /></el-icon>
          </div>
        </div>
      </el-form-item>
      <el-form-item>
        <el-checkbox v-model="loginForm.remember">记住我</el-checkbox>
      </el-form-item>
    </el-form>

    <!-- 注册表单 -->
    <el-form
      v-else
      ref="registerFormRef"
      :model="registerForm"
      :rules="registerRules"
      label-width="80px"
      @keyup.enter="handleRegister"
    >
      <el-form-item label="用户名" prop="username">
        <el-input
          v-model="registerForm.username"
          placeholder="3-20个字符"
          :prefix-icon="User"
        />
      </el-form-item>
      <el-form-item label="邮箱" prop="email">
        <el-input
          v-model="registerForm.email"
          placeholder="请输入邮箱"
          :prefix-icon="Message"
        />
      </el-form-item>
      <el-form-item label="密码" prop="password">
        <el-input
          v-model="registerForm.password"
          type="password"
          placeholder="6-20个字符"
          :prefix-icon="Lock"
          show-password
        />
      </el-form-item>
      <el-form-item label="确认密码" prop="confirmPassword">
        <el-input
          v-model="registerForm.confirmPassword"
          type="password"
          placeholder="请再次输入密码"
          :prefix-icon="Lock"
          show-password
        />
      </el-form-item>
    </el-form>

    <template #footer>
      <div class="dialog-footer">
        <div class="switch-mode">
          <span v-if="!isRegister">
            还没有账号？
            <el-link type="primary" @click="switchToRegister">立即注册</el-link>
          </span>
          <span v-else>
            已有账号？
            <el-link type="primary" @click="switchToLogin">返回登录</el-link>
          </span>
        </div>
        <div class="actions">
          <el-button @click="handleClose">取消</el-button>
          <el-button
            v-if="!isRegister"
            type="primary"
            @click="handleLogin"
            :loading="loading"
          >
            登录
          </el-button>
          <el-button
            v-else
            type="primary"
            @click="handleRegister"
            :loading="loading"
          >
            注册
          </el-button>
        </div>
      </div>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { ElMessage, FormInstance, FormRules } from 'element-plus'
import { User, Lock, Key, Loading, Message } from '@element-plus/icons-vue'
import { useUserStore } from '../stores/user'
import { userApi } from '../api/user'

const props = defineProps<{
  modelValue: boolean
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: boolean): void
  (e: 'success'): void
}>()

const userStore = useUserStore()
const loginFormRef = ref<FormInstance>()
const registerFormRef = ref<FormInstance>()
const loading = ref(false)
const captchaUrl = ref('')
const captchaKey = ref('')
const isRegister = ref(false)

// 登录表单
const loginForm = ref({
  username: '',
  password: '',
  remember: false,
  captcha: '',
  captcha_key: ''
})

// 注册表单
const registerForm = ref({
  username: '',
  email: '',
  password: '',
  confirmPassword: ''
})

// 确认密码校验器
const validateConfirmPassword = (_rule: any, value: string, callback: any) => {
  if (value !== registerForm.value.password) {
    callback(new Error('两次输入的密码不一致'))
  } else {
    callback()
  }
}

const loginRules: FormRules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { min: 3, max: 20, message: '长度在3到20个字符', trigger: 'blur' }
  ],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 6, max: 20, message: '长度在6到20个字符', trigger: 'blur' }
  ],
  captcha: [
    { required: true, message: '请输入验证码', trigger: 'blur' },
    { len: 4, message: '验证码长度为4位', trigger: 'blur' }
  ]
}

const registerRules: FormRules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { min: 3, max: 20, message: '长度在3到20个字符', trigger: 'blur' }
  ],
  email: [
    { required: true, message: '请输入邮箱', trigger: 'blur' },
    { type: 'email', message: '请输入有效的邮箱地址', trigger: 'blur' }
  ],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 6, max: 20, message: '长度在6到20个字符', trigger: 'blur' }
  ],
  confirmPassword: [
    { required: true, message: '请确认密码', trigger: 'blur' },
    { validator: validateConfirmPassword, trigger: 'blur' }
  ]
}

const dialogVisible = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value)
})

// 获取验证码
const getCaptcha = async () => {
  try {
    const response = await userApi.getCaptcha()
    captchaUrl.value = '/api/captcha/image/' + response.hashkey + '/'
    captchaKey.value = response.hashkey
    loginForm.value.captcha_key = response.hashkey
  } catch (error) {
    console.error('Failed to get captcha:', error)
    ElMessage.error('获取验证码失败')
  }
}

// 刷新验证码
const refreshCaptcha = () => {
  loginForm.value.captcha = ''
  getCaptcha()
}

// 切换到注册
const switchToRegister = () => {
  isRegister.value = true
}

// 切换到登录
const switchToLogin = () => {
  isRegister.value = false
  getCaptcha()
}

// 登录提交
const handleLogin = async () => {
  if (!loginFormRef.value) return

  await loginFormRef.value.validate(async (valid) => {
    if (valid) {
      loading.value = true
      try {
        const loginData = {
          username: loginForm.value.username,
          password: loginForm.value.password,
          remember: loginForm.value.remember,
          captcha_key: loginForm.value.captcha_key,
          captcha_value: loginForm.value.captcha
        }

        await userStore.login(loginData)
        ElMessage.success('登录成功')
        handleClose()
        emit('success')
      } catch (error: any) {
        console.error('Login error:', error)

        let errorMessage = '登录失败，请检查用户名、密码和验证码'
        if (error.response?.data?.error) {
          errorMessage = error.response.data.error
        } else if (error.message) {
          errorMessage = error.message
        }

        ElMessage.error(errorMessage)
        refreshCaptcha()
      } finally {
        loading.value = false
      }
    }
  })
}

// 注册提交
const handleRegister = async () => {
  if (!registerFormRef.value) return

  await registerFormRef.value.validate(async (valid) => {
    if (valid) {
      loading.value = true
      try {
        await userStore.register({
          username: registerForm.value.username,
          email: registerForm.value.email,
          password: registerForm.value.password,
          confirmPassword: registerForm.value.confirmPassword
        })
        ElMessage.success('注册成功')
        handleClose()
        emit('success')
      } catch (error: any) {
        console.error('Register error:', error)

        let errorMessage = '注册失败，请稍后重试'
        if (error.response?.data?.error) {
          errorMessage = error.response.data.error
        } else if (error.message) {
          errorMessage = error.message
        }

        ElMessage.error(errorMessage)
      } finally {
        loading.value = false
      }
    }
  })
}

const handleClose = () => {
  dialogVisible.value = false
  isRegister.value = false
  if (loginFormRef.value) {
    loginFormRef.value.resetFields()
  }
  if (registerFormRef.value) {
    registerFormRef.value.resetFields()
  }
  loginForm.value = {
    username: '',
    password: '',
    remember: false,
    captcha: '',
    captcha_key: ''
  }
  registerForm.value = {
    username: '',
    email: '',
    password: '',
    confirmPassword: ''
  }
}

// 组件挂载时获取验证码
onMounted(() => {
  getCaptcha()
})
</script>

<style scoped>
.dialog-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  width: 100%;
}

.switch-mode {
  font-size: 13px;
  color: #909399;
}

.actions {
  display: flex;
  gap: 12px;
}

:deep(.el-form-item__content) {
  justify-content: flex-start;
}

.captcha-container {
  display: flex;
  gap: 12px;
  align-items: center;
}

.captcha-container .el-input {
  flex: 1;
}

.captcha-image {
  width: 120px;
  height: 40px;
  border: 1px solid #dcdfe6;
  border-radius: 4px;
  overflow: hidden;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
}

.captcha-image img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.captcha-image .loading {
  font-size: 24px;
  color: #909399;
  animation: rotate 1s linear infinite;
}

@keyframes rotate {
  from {
    transform: rotate(0deg);
  }
  to {
    transform: rotate(360deg);
  }
}
</style>
