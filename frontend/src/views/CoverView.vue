<template>
  <div class="cover-view" @click="handleEnter" :class="{ 'is-leaving': isLeaving }">
    <canvas ref="canvasRef" class="ink-canvas"></canvas>

    <div class="cover-overlay" :class="{ 'visible': textVisible }">
      <div class="title-group">
        <h1 class="cover-title">
          <span v-for="(char, i) in titleChars" :key="i" class="char" :style="{ animationDelay: `${1.2 + i * 0.14}s` }">{{ char }}</span>
        </h1>
        <div class="gold-line"></div>
        <p class="cover-subtitle">为旧地图赋予新生命</p>
      </div>
      <p class="click-hint" :class="{ 'visible': hintVisible }">— 点击进入 —</p>
    </div>

    <!-- 涟漪效果 -->
    <div v-if="rippleActive" class="ripple" :style="rippleStyle"></div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'

const router = useRouter()
const canvasRef = ref<HTMLCanvasElement | null>(null)
const textVisible = ref(false)
const hintVisible = ref(false)
const isLeaving = ref(false)
const rippleActive = ref(false)
const rippleStyle = ref({})

const titleChars = '湖北历史地图资源库'.split('')

let animFrameId = 0
let W = 0, H = 0

// ===================== 粒子层：远景星尘 =====================

interface Star {
  x: number; y: number; vx: number; vy: number
  r: number; baseAlpha: number; phase: number
}

const stars: Star[] = []
const STAR_COUNT = 120

const initStars = () => {
  stars.length = 0
  for (let i = 0; i < STAR_COUNT; i++) {
    stars.push({
      x: Math.random() * W, y: Math.random() * H,
      vx: (Math.random() - 0.5) * 0.15, vy: (Math.random() - 0.5) * 0.1,
      r: 0.5 + Math.random() * 1.5,
      baseAlpha: 0.15 + Math.random() * 0.35,
      phase: Math.random() * Math.PI * 2
    })
  }
}

const drawStars = (ctx: CanvasRenderingContext2D, t: number) => {
  for (const s of stars) {
    s.x += s.vx; s.y += s.vy
    if (s.x < -5) s.x = W + 5
    if (s.x > W + 5) s.x = -5
    if (s.y < -5) s.y = H + 5
    if (s.y > H + 5) s.y = -5
    const flicker = s.baseAlpha * (0.6 + 0.4 * Math.sin(t * 0.0008 + s.phase))
    ctx.beginPath()
    ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2)
    ctx.fillStyle = `rgba(200, 180, 140, ${flicker})`
    ctx.fill()
  }
}

// ===================== 墨迹笔触层：循环绘制与消散 =====================

interface InkStroke {
  points: { x: number; y: number }[]
  maxLen: number
  speed: number
  angle: number
  curve: number
  width: number
  opacity: number
  color: string
  headGlow: number
  life: number  // 0..1
  maxLife: number
  born: number
  type: 'river' | 'mountain' | 'border' | 'contour'
}

const strokes: InkStroke[] = []
const MAX_STROKES = 14

const strokeColors: Record<InkStroke['type'], string> = {
  river: '201,168,76',
  mountain: '140,130,100',
  border: '170,155,110',
  contour: '120,140,160'
}

const spawnStroke = (t: number): InkStroke => {
  const types: InkStroke['type'][] = ['river', 'mountain', 'border', 'contour']
  const type = types[Math.floor(Math.random() * types.length)]
  const cx = W * 0.5, cy = H * 0.5
  const spread = Math.min(W, H) * 0.38
  const angle = Math.random() * Math.PI * 2
  const dist = Math.random() * spread * 0.4

  return {
    points: [{ x: cx + Math.cos(angle) * dist, y: cy + Math.sin(angle) * dist }],
    maxLen: 60 + Math.floor(Math.random() * 140),
    speed: 0.4 + Math.random() * 1.0,
    angle: angle + (Math.random() - 0.5) * 0.6,
    curve: (Math.random() - 0.5) * 0.03,
    width: type === 'river' ? 1.2 + Math.random() * 2.2 : 0.6 + Math.random() * 1.4,
    opacity: 0.2 + Math.random() * 0.45,
    color: strokeColors[type],
    headGlow: type === 'river' ? 0.12 : 0.06,
    life: 0,
    maxLife: 400 + Math.random() * 600,
    born: t,
    type
  }
}

const updateStrokes = (ctx: CanvasRenderingContext2D, t: number, dt: number) => {
  // 按需补充笔触
  while (strokes.length < MAX_STROKES) {
    strokes.push(spawnStroke(t))
  }

  for (let i = strokes.length - 1; i >= 0; i--) {
    const s = strokes[i]
    s.life += dt

    const progress = s.life / s.maxLife

    // 阶段：绘制中 (0~0.5) → 停留 (0.5~0.7) → 消散 (0.7~1.0)
    if (progress < 0.5 && s.points.length < s.maxLen) {
      // 绘制中
      s.angle += s.curve + (Math.random() - 0.5) * 0.06
      const step = s.speed * (1 + Math.random() * 0.4)
      const head = s.points[s.points.length - 1]
      s.points.push({
        x: head.x + Math.cos(s.angle) * step,
        y: head.y + Math.sin(s.angle) * step
      })
    }

    // 整体透明度
    let alpha: number
    if (progress < 0.1) {
      alpha = progress / 0.1
    } else if (progress < 0.6) {
      alpha = 1
    } else if (progress < 1.0) {
      alpha = 1 - (progress - 0.6) / 0.4
    } else {
      // 生命结束，重生
      strokes[i] = spawnStroke(t)
      continue
    }

    const finalAlpha = s.opacity * alpha

    // 绘制路径
    if (s.points.length >= 2) {
      ctx.beginPath()
      ctx.moveTo(s.points[0].x, s.points[0].y)
      for (let j = 1; j < s.points.length - 1; j++) {
        const xc = (s.points[j].x + s.points[j + 1].x) / 2
        const yc = (s.points[j].y + s.points[j + 1].y) / 2
        ctx.quadraticCurveTo(s.points[j].x, s.points[j].y, xc, yc)
      }
      const last = s.points[s.points.length - 1]
      ctx.lineTo(last.x, last.y)
      ctx.strokeStyle = `rgba(${s.color}, ${finalAlpha})`
      ctx.lineWidth = s.width
      ctx.lineCap = 'round'
      ctx.lineJoin = 'round'
      ctx.stroke()

      // 笔尖光晕
      if (progress < 0.5) {
        ctx.beginPath()
        ctx.arc(last.x, last.y, s.width * 4, 0, Math.PI * 2)
        ctx.fillStyle = `rgba(${s.color}, ${s.headGlow * alpha})`
        ctx.fill()
      }
    }
  }
}

// ===================== 印章层：古风篆刻印记 =====================

interface Seal {
  x: number; y: number; size: number
  rotation: number; alpha: number; targetAlpha: number
  born: number; lifetime: number
  chars: string
}

const seals: Seal[] = []
const SEAL_CHARS = ['舆', '图', '楚', '汉', '鄂', '江', '夏', '湖', '广', '山', '水', '城', '志', '府', '县', '疆', '域', '道', '路', '津']
const MAX_SEALS = 5

const spawnSeal = (t: number): Seal => {
  const margin = 80
  return {
    x: margin + Math.random() * (W - margin * 2),
    y: margin + Math.random() * (H - margin * 2),
    size: 28 + Math.random() * 28,
    rotation: (Math.random() - 0.5) * 0.3,
    alpha: 0,
    targetAlpha: 0.06 + Math.random() * 0.10,
    born: t,
    lifetime: 7000 + Math.random() * 12000,
    chars: SEAL_CHARS[Math.floor(Math.random() * SEAL_CHARS.length)]
  }
}

const drawSeals = (ctx: CanvasRenderingContext2D, t: number, dt: number) => {
  while (seals.length < MAX_SEALS) {
    seals.push(spawnSeal(t))
  }

  for (let i = seals.length - 1; i >= 0; i--) {
    const s = seals[i]
    const age = t - s.born
    const progress = age / s.lifetime

    if (progress > 1) {
      seals[i] = spawnSeal(t)
      continue
    }

    // 淡入 → 停留 → 淡出
    if (progress < 0.15) {
      s.alpha = s.targetAlpha * (progress / 0.15)
    } else if (progress < 0.7) {
      s.alpha = s.targetAlpha
    } else {
      s.alpha = s.targetAlpha * (1 - (progress - 0.7) / 0.3)
    }

    ctx.save()
    ctx.translate(s.x, s.y)
    ctx.rotate(s.rotation)
    ctx.globalAlpha = s.alpha

    // 方形边框
    const half = s.size / 2
    ctx.strokeStyle = '#c9a84c'
    ctx.lineWidth = 1.5
    ctx.strokeRect(-half, -half, s.size, s.size)

    // 篆字
    ctx.fillStyle = '#c9a84c'
    ctx.font = `bold ${s.size * 0.55}px serif`
    ctx.textAlign = 'center'
    ctx.textBaseline = 'middle'
    ctx.fillText(s.chars, 0, 1)

    ctx.globalAlpha = 1
    ctx.restore()
  }
}

// ===================== 浮动文字层：地图名/时期/描述随机浮现 =====================

interface FloatingText {
  x: number; y: number; vy: number
  text: string; size: number
  alpha: number; targetAlpha: number
  born: number; lifetime: number
  color: string
}

const floatingTexts: FloatingText[] = []
const MAX_FLOAT_TEXTS = 6

// 随机展示的地图名、时期名、描述性文字
const FLOAT_TEXT_POOL: { text: string; size: number; color: string }[] = [
  // 地图名
  { text: '湖广通志', size: 22, color: '201,168,76' },
  { text: '江夏县舆图', size: 18, color: '170,155,110' },
  { text: '汉口镇图', size: 20, color: '201,168,76' },
  { text: '武昌府境', size: 20, color: '170,155,110' },
  { text: '大清一统舆图', size: 24, color: '201,168,76' },
  { text: '湖北省全图', size: 22, color: '170,155,110' },
  { text: '武汉三镇图', size: 20, color: '201,168,76' },
  { text: '扬子江图', size: 18, color: '170,155,110' },
  { text: '蒲圻县分区图', size: 16, color: '160,140,100' },
  { text: '汉阳县疆域', size: 18, color: '160,140,100' },
  // 时期名
  { text: '清康熙二十三年', size: 14, color: '140,160,180' },
  { text: '清乾隆二年', size: 14, color: '140,160,180' },
  { text: '民国时期', size: 16, color: '140,160,180' },
  { text: '清光绪年间', size: 14, color: '140,160,180' },
  { text: '清同治十年', size: 14, color: '140,160,180' },
  { text: '清道光十二年', size: 14, color: '140,160,180' },
  { text: '晚清', size: 18, color: '140,160,180' },
  { text: '清末民初', size: 16, color: '140,160,180' },
  // 描述性文字
  { text: '山川形胜', size: 20, color: '140,130,100' },
  { text: '疆域沿革', size: 18, color: '140,130,100' },
  { text: '城池规制', size: 18, color: '140,130,100' },
  { text: '水道源流', size: 16, color: '140,130,100' },
  { text: '津渡关隘', size: 16, color: '140,130,100' },
  { text: '千年城廓', size: 22, color: '201,168,76' },
  { text: '山河故迹', size: 20, color: '201,168,76' },
  // 数据信息
  { text: '2,208 幅地图', size: 14, color: '120,140,160' },
  { text: '628 种历史时期', size: 13, color: '120,140,160' },
  { text: '746 个地理区域', size: 13, color: '120,140,160' },
  { text: '清代 · 920幅', size: 13, color: '120,140,160' },
  { text: '民国 · 696幅', size: 13, color: '120,140,160' },
  { text: '政区图 · 719幅', size: 13, color: '120,140,160' },
  { text: '城市图 · 502幅', size: 13, color: '120,140,160' },
]

const spawnFloatingText = (t: number): FloatingText => {
  const pool = FLOAT_TEXT_POOL[Math.floor(Math.random() * FLOAT_TEXT_POOL.length)]
  const margin = 60
  return {
    x: margin + Math.random() * (W - margin * 2),
    y: H * 0.3 + Math.random() * H * 0.4,
    vy: -0.01 - Math.random() * 0.03,  // 缓缓上飘
    text: pool.text,
    size: pool.size,
    alpha: 0,
    targetAlpha: 0.06 + Math.random() * 0.10,
    born: t,
    lifetime: 6000 + Math.random() * 10000,
    color: pool.color
  }
}

const drawFloatingTexts = (ctx: CanvasRenderingContext2D, t: number) => {
  while (floatingTexts.length < MAX_FLOAT_TEXTS) {
    floatingTexts.push(spawnFloatingText(t))
  }

  for (let i = floatingTexts.length - 1; i >= 0; i--) {
    const ft = floatingTexts[i]
    const age = t - ft.born
    const progress = age / ft.lifetime

    if (progress > 1) {
      floatingTexts[i] = spawnFloatingText(t)
      continue
    }

    ft.y += ft.vy

    // 淡入 → 停留 → 淡出
    if (progress < 0.12) {
      ft.alpha = ft.targetAlpha * (progress / 0.12)
    } else if (progress < 0.65) {
      ft.alpha = ft.targetAlpha
    } else {
      ft.alpha = ft.targetAlpha * (1 - (progress - 0.65) / 0.35)
    }

    ctx.globalAlpha = ft.alpha
    ctx.fillStyle = `rgba(${ft.color}, 1)`
    ctx.font = `${ft.size}px serif`
    ctx.textAlign = 'center'
    ctx.textBaseline = 'middle'
    ctx.fillText(ft.text, ft.x, ft.y)
    ctx.globalAlpha = 1
  }
}

// ===================== 罗盘层：缓慢旋转的古罗盘 =====================

const drawCompass = (ctx: CanvasRenderingContext2D, t: number) => {
  const cx = W * 0.5, cy = H * 0.5
  const r = Math.min(W, H) * 0.22
  const rotation = t * 0.00003  // 极慢旋转

  ctx.save()
  ctx.translate(cx, cy)
  ctx.rotate(rotation)
  ctx.globalAlpha = 0.04 + 0.02 * Math.sin(t * 0.0003)

  // 外圈
  ctx.beginPath()
  ctx.arc(0, 0, r, 0, Math.PI * 2)
  ctx.strokeStyle = '#c9a84c'
  ctx.lineWidth = 1
  ctx.stroke()

  // 内圈
  ctx.beginPath()
  ctx.arc(0, 0, r * 0.7, 0, Math.PI * 2)
  ctx.stroke()

  // 方位线
  const directions = ['北', '东', '南', '西']
  for (let i = 0; i < 4; i++) {
    const a = (i * Math.PI) / 2
    // 线
    ctx.beginPath()
    ctx.moveTo(0, 0)
    ctx.lineTo(Math.cos(a) * r, Math.sin(a) * r)
    ctx.strokeStyle = '#c9a84c'
    ctx.lineWidth = 0.5
    ctx.stroke()
    // 字
    ctx.save()
    ctx.translate(Math.cos(a) * r * 0.85, Math.sin(a) * r * 0.85)
    ctx.rotate(-rotation)  // 反转让文字始终正
    ctx.fillStyle = '#c9a84c'
    ctx.font = `${r * 0.1}px serif`
    ctx.textAlign = 'center'
    ctx.textBaseline = 'middle'
    ctx.fillText(directions[i], 0, 0)
    ctx.restore()
  }

  // 刻度
  for (let i = 0; i < 24; i++) {
    const a = (i * Math.PI * 2) / 24
    const inner = i % 6 === 0 ? r * 0.88 : r * 0.92
    ctx.beginPath()
    ctx.moveTo(Math.cos(a) * inner, Math.sin(a) * inner)
    ctx.lineTo(Math.cos(a) * r, Math.sin(a) * r)
    ctx.strokeStyle = '#c9a84c'
    ctx.lineWidth = i % 6 === 0 ? 0.8 : 0.3
    ctx.stroke()
  }

  ctx.globalAlpha = 1
  ctx.restore()
}

// ===================== 漂浮墨点层：大气感 =====================

interface FloatDot {
  x: number; y: number; vx: number; vy: number
  r: number; alpha: number; phase: number; freq: number
  born: number; lifetime: number
}

const floatDots: FloatDot[] = []
const MAX_FLOAT_DOTS = 30

const spawnFloatDot = (t: number): FloatDot => {
  return {
    x: Math.random() * W, y: Math.random() * H,
    vx: (Math.random() - 0.5) * 0.08,
    vy: -0.02 - Math.random() * 0.06,  // 缓缓上浮
    r: 2 + Math.random() * 5,
    alpha: 0.02 + Math.random() * 0.05,
    phase: Math.random() * Math.PI * 2,
    freq: 0.0005 + Math.random() * 0.001,
    born: t,
    lifetime: 12000 + Math.random() * 18000
  }
}

const drawFloatDots = (ctx: CanvasRenderingContext2D, t: number) => {
  while (floatDots.length < MAX_FLOAT_DOTS) {
    floatDots.push(spawnFloatDot(t))
  }

  for (let i = floatDots.length - 1; i >= 0; i--) {
    const d = floatDots[i]
    const age = t - d.born
    const progress = age / d.lifetime

    if (progress > 1) {
      floatDots[i] = spawnFloatDot(t)
      continue
    }

    d.x += d.vx + Math.sin(t * d.freq + d.phase) * 0.15
    d.y += d.vy

    // 呼吸透明度
    let alpha = d.alpha * (0.5 + 0.5 * Math.sin(t * d.freq * 2 + d.phase))
    if (progress < 0.1) alpha *= progress / 0.1
    else if (progress > 0.7) alpha *= (1 - progress) / 0.3

    ctx.beginPath()
    ctx.arc(d.x, d.y, d.r, 0, Math.PI * 2)
    ctx.fillStyle = `rgba(201, 168, 76, ${alpha})`
    ctx.fill()
  }
}

// ===================== 水波纹层：偶发涟漪 =====================

interface WaterRipple {
  x: number; y: number; r: number; maxR: number
  alpha: number; born: number; lifetime: number
}

const waterRipples: WaterRipple[] = []
let nextRippleTime = 3000

const drawWaterRipples = (ctx: CanvasRenderingContext2D, t: number) => {
  // 随机生成涟漪
  if (t > nextRippleTime) {
    const margin = 100
    waterRipples.push({
      x: margin + Math.random() * (W - margin * 2),
      y: margin + Math.random() * (H - margin * 2),
      r: 0,
      maxR: 60 + Math.random() * 120,
      alpha: 0.08 + Math.random() * 0.06,
      born: t,
      lifetime: 3000 + Math.random() * 2000
    })
    nextRippleTime = t + 2000 + Math.random() * 5000
  }

  for (let i = waterRipples.length - 1; i >= 0; i--) {
    const rp = waterRipples[i]
    const age = t - rp.born
    const progress = age / rp.lifetime

    if (progress > 1) {
      waterRipples.splice(i, 1)
      continue
    }

    rp.r = rp.maxR * progress
    const alpha = rp.alpha * (1 - progress)

    ctx.beginPath()
    ctx.arc(rp.x, rp.y, rp.r, 0, Math.PI * 2)
    ctx.strokeStyle = `rgba(201, 168, 76, ${alpha})`
    ctx.lineWidth = 0.8
    ctx.stroke()

    // 第二圈
    if (progress > 0.15) {
      const p2 = (progress - 0.15) / 0.85
      const r2 = rp.maxR * p2
      const a2 = rp.alpha * 0.5 * (1 - p2)
      ctx.beginPath()
      ctx.arc(rp.x, rp.y, r2, 0, Math.PI * 2)
      ctx.strokeStyle = `rgba(201, 168, 76, ${a2})`
      ctx.lineWidth = 0.5
      ctx.stroke()
    }
  }
}

// ===================== 主渲染循环 =====================

let lastTime = 0

const animate = (now: number) => {
  const canvas = canvasRef.value
  if (!canvas) return
  const ctx = canvas.getContext('2d')!
  const dpr = window.devicePixelRatio || 1
  const dt = lastTime ? Math.min(now - lastTime, 50) : 16
  lastTime = now

  // 先用纯色清屏（在 scale 之前，覆盖完整 canvas 物理尺寸）
  ctx.fillStyle = '#080e1a'
  ctx.fillRect(0, 0, canvas.width, canvas.height)

  ctx.save()
  ctx.scale(dpr, dpr)

  // 缓慢游移的深蓝光晕（氛围叠加）
  const glow1X = W * 0.5 + Math.sin(now * 0.0001) * W * 0.15
  const glow1Y = H * 0.5 + Math.cos(now * 0.00013) * H * 0.1
  const bgGrd = ctx.createRadialGradient(glow1X, glow1Y, 0, glow1X, glow1Y, Math.max(W, H) * 0.5)
  bgGrd.addColorStop(0, 'rgba(15,30,53,0.6)')
  bgGrd.addColorStop(1, 'rgba(8,14,26,0)')
  ctx.fillStyle = bgGrd
  ctx.fillRect(0, 0, W, H)

  // 第二层微弱暖光
  const glow2X = W * 0.5 - Math.sin(now * 0.00007) * W * 0.12
  const glow2Y = H * 0.5 - Math.cos(now * 0.00009) * H * 0.08
  const bgGrd2 = ctx.createRadialGradient(glow2X, glow2Y, 0, glow2X, glow2Y, Math.max(W, H) * 0.35)
  bgGrd2.addColorStop(0, 'rgba(201,168,76,0.02)')
  bgGrd2.addColorStop(1, 'rgba(201,168,76,0)')
  ctx.fillStyle = bgGrd2
  ctx.fillRect(0, 0, W, H)

  // 逐层绘制
  drawStars(ctx, now)          // 第1层：远景星尘
  drawCompass(ctx, now)        // 第2层：罗盘底纹
  drawWaterRipples(ctx, now)   // 第3层：水波涟漪
  drawFloatingTexts(ctx, now)  // 第4层：浮动文字（地图名/时期/数据）
  updateStrokes(ctx, now, dt)  // 第5层：墨迹笔触（核心）
  drawSeals(ctx, now, dt)      // 第6层：篆刻印章
  drawFloatDots(ctx, now)      // 第7层：漂浮墨点

  // 中心呼吸光晕
  const glowAlpha = 0.08 + 0.04 * Math.sin(now * 0.0005)
  const glowR = Math.min(W, H) * (0.3 + 0.02 * Math.sin(now * 0.0003))
  const grd = ctx.createRadialGradient(W / 2, H / 2, 0, W / 2, H / 2, glowR)
  grd.addColorStop(0, `rgba(201, 168, 76, ${glowAlpha})`)
  grd.addColorStop(0.5, `rgba(201, 168, 76, ${glowAlpha * 0.3})`)
  grd.addColorStop(1, 'rgba(201, 168, 76, 0)')
  ctx.fillStyle = grd
  ctx.fillRect(0, 0, W, H)

  // 画面暗角（vignette）
  const vigGrd = ctx.createRadialGradient(W / 2, H / 2, Math.min(W, H) * 0.3, W / 2, H / 2, Math.max(W, H) * 0.75)
  vigGrd.addColorStop(0, 'rgba(0,0,0,0)')
  vigGrd.addColorStop(1, 'rgba(0,0,0,0.4)')
  ctx.fillStyle = vigGrd
  ctx.fillRect(0, 0, W, H)

  ctx.restore()

  animFrameId = requestAnimationFrame(animate)
}

// ===================== 初始化 =====================

const resizeCanvas = () => {
  const canvas = canvasRef.value
  if (!canvas) return
  const dpr = window.devicePixelRatio || 1
  W = window.innerWidth
  H = window.innerHeight
  canvas.width = W * dpr
  canvas.height = H * dpr
  canvas.style.width = W + 'px'
  canvas.style.height = H + 'px'
  initStars()
}

let textTimer: ReturnType<typeof setTimeout> | null = null
let hintTimer: ReturnType<typeof setTimeout> | null = null

onMounted(() => {
  resizeCanvas()
  window.addEventListener('resize', resizeCanvas)
  animFrameId = requestAnimationFrame(animate)

  textTimer = setTimeout(() => { textVisible.value = true }, 1800)
  hintTimer = setTimeout(() => { hintVisible.value = true }, 4000)
})

onUnmounted(() => {
  cancelAnimationFrame(animFrameId)
  window.removeEventListener('resize', resizeCanvas)
  if (textTimer) clearTimeout(textTimer)
  if (hintTimer) clearTimeout(hintTimer)
})

// ===================== 点击进入 =====================

const handleEnter = (e: MouseEvent) => {
  if (isLeaving.value) return
  isLeaving.value = true

  rippleStyle.value = {
    left: e.clientX + 'px',
    top: e.clientY + 'px'
  }
  rippleActive.value = true

  setTimeout(() => { router.replace('/browse') }, 800)
}
</script>

<style scoped>
.cover-view {
  position: fixed;
  inset: 0;
  background: #080e1a;
  cursor: pointer;
  z-index: 9999;
  overflow: hidden;
}

.ink-canvas {
  position: absolute;
  inset: 0;
}

.cover-overlay {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  opacity: 0;
  transition: opacity 1.2s ease;
  pointer-events: none;
}
.cover-overlay.visible {
  opacity: 1;
}

.title-group {
  text-align: center;
}

.cover-title {
  font-size: 52px;
  font-weight: 700;
  color: #f0e6d0;
  letter-spacing: 12px;
  margin: 0;
  display: flex;
  gap: 4px;
  justify-content: center;
}

.char {
  display: inline-block;
  opacity: 0;
  transform: translateY(20px);
  animation: charIn 0.6s ease forwards;
}

@keyframes charIn {
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.gold-line {
  width: 120px;
  height: 2px;
  background: linear-gradient(90deg, transparent, #c9a84c, transparent);
  margin: 20px auto;
  animation: lineIn 1s ease 2.2s both;
}

@keyframes lineIn {
  from { width: 0; opacity: 0; }
  to { width: 120px; opacity: 1; }
}

.cover-subtitle {
  font-size: 16px;
  color: #c9a84c;
  letter-spacing: 4px;
  margin: 0;
  opacity: 0;
  animation: fadeIn 1s ease 2.5s forwards;
}

/* 标题整体呼吸 */
.cover-overlay.visible .title-group {
  animation: breathe 6s ease-in-out 3s infinite;
}

@keyframes breathe {
  0%, 100% { transform: scale(1); opacity: 1; }
  50% { transform: scale(1.01); opacity: 0.85; }
}

.click-hint {
  position: absolute;
  bottom: 80px;
  left: 50%;
  transform: translateX(-50%);
  font-size: 13px;
  color: rgba(255, 255, 255, 0.25);
  letter-spacing: 6px;
  opacity: 0;
  transition: opacity 0.8s ease;
  white-space: nowrap;
}
.click-hint.visible {
  opacity: 1;
  animation: hintPulse 3s ease-in-out infinite;
}

@keyframes fadeIn {
  to { opacity: 1; }
}

@keyframes hintPulse {
  0%, 100% { opacity: 0.2; }
  50% { opacity: 0.5; }
}

/* 涟漪 */
.ripple {
  position: absolute;
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: rgba(201, 168, 76, 0.5);
  transform: translate(-50%, -50%) scale(1);
  animation: rippleExpand 0.8s ease-out forwards;
  pointer-events: none;
}

@keyframes rippleExpand {
  to {
    transform: translate(-50%, -50%) scale(250);
    opacity: 0;
  }
}

/* 离开过渡 */
.cover-view.is-leaving .cover-overlay {
  opacity: 0 !important;
  transition: opacity 0.4s ease;
}
.cover-view.is-leaving .ink-canvas {
  opacity: 0;
  transition: opacity 0.6s ease;
}

/* 响应式 */
@media (max-width: 768px) {
  .cover-title {
    font-size: 32px;
    letter-spacing: 6px;
  }
  .cover-subtitle {
    font-size: 13px;
  }
  .click-hint {
    bottom: 40px;
  }
}
</style>
