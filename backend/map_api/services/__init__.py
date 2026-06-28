# API配置
# 调试阶段：将 MiniMax-M3 端点与 API Key 内置为默认值，方便本地调试
# 后期切回环境变量时，删除下面两行 setdefault 即可
# 注意：环境变量 ANTHROPIC_AUTH_TOKEN 仍可覆盖此默认值
import os

os.environ.setdefault('ANTHROPIC_BASE_URL', 'https://api.minimaxi.com/anthropic')
os.environ.setdefault('ANTHROPIC_AUTH_TOKEN', 'sk-cp-2Ib_j83iMl8UeiDtI59mw_hxvIUUXJIuB8qjfOpPTotKS7JkLdrNJ4Jvt3eJ-m_wIVy9uNerMyQc6P626-piQcPGdTc4ZJfgfxQtEcruIgeT3klPJGGm6jc')
