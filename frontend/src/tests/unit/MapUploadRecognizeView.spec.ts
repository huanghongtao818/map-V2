/**
 * 上传识别入库页面 - 前端单元测试 (TDD)
 *
 * 测试 MapUploadRecognizeView.vue 组件：
 * - 渲染上传区域与按钮
 * - 文件选择 → 按钮启用
 * - 点击按钮 → 调用 POST /api/ai/upload-recognize/ (FormData)
 * - 成功时显示结果汇总与每行结果
 * - API 失败时显示错误消息
 * - 已创建行可跳转详情页
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import ElementPlus from 'element-plus'
import { useRouter } from 'vue-router'

// Mock API
vi.mock('@/api', () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn()
  }
}))

// Mock vue-router
vi.mock('vue-router', () => ({
  useRouter: vi.fn(),
  useRoute: vi.fn(() => ({ params: {} }))
}))

// Mock ElMessage（element-plus 的全局消息）
vi.mock('element-plus', async () => {
  const actual = await vi.importActual<typeof import('element-plus')>('element-plus')
  return {
    ...actual,
    ElMessage: {
      success: vi.fn(),
      error: vi.fn(),
      warning: vi.fn(),
      info: vi.fn()
    }
  }
})

import api from '@/api'
import MapUploadRecognizeView from '@/views/MapUploadRecognizeView.vue'
import { ElMessage } from 'element-plus'

// vi.mocked 在 axios 实例上类型推断不足，用 as any 兜底
const mockApi = api as any

describe('MapUploadRecognizeView - 上传识别入库', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    // 默认 mock router
    ;(useRouter as any).mockReturnValue({ push: vi.fn() })
  })

  const mountComponent = () => {
    return mount(MapUploadRecognizeView, {
      global: {
        plugins: [ElementPlus],
        stubs: {
          'router-link': true,
          'router-view': true,
          // el-tag 在 el-table 内在 jsdom 下渲染崩溃，stub 为简单 span
          'el-tag': {
            template: '<span class="el-tag-stub"><slot/></span>'
          },
          // el-table 在 jsdom 下也有渲染问题，stub 为简单列表
          'el-table': {
            template: '<div class="el-table-stub"><div v-for="(row,i) in data" :key="i" class="el-table-row"><slot :row="row" :index="i"/></div></div>',
            props: ['data']
          },
          'el-table-column': {
            template: '<div class="el-table-col"><slot/></div>',
            props: ['prop', 'label']
          }
        }
      }
    })
  }

  describe('页面渲染', () => {
    it('test_renders_page_title_and_upload_area', () => {
      const wrapper = mountComponent()
      // 页面标题
      expect(wrapper.text()).toContain('上传识别')
      // 应该有 el-upload 组件
      expect(wrapper.find('.el-upload').exists()).toBe(true)
    })

    it('test_renders_recognize_button', () => {
      const wrapper = mountComponent()
      const button = wrapper.find('button')
      // 至少有一个按钮
      expect(button.exists()).toBe(true)
      // 按钮文案包含"识别"
      expect(wrapper.text()).toContain('识别')
    })
  })

  describe('按钮状态', () => {
    it('test_recognize_button_disabled_when_no_files', () => {
      const wrapper = mountComponent()
      // 找到主操作按钮（包含"识别"文案的按钮）
      const buttons = wrapper.findAll('button')
      const recognizeBtn = buttons.find(b => b.text().includes('识别'))
      expect(recognizeBtn).toBeDefined()
      expect(recognizeBtn!.attributes('disabled')).toBeDefined()
    })

    it('test_selecting_files_enables_button', async () => {
      const wrapper = mountComponent()
      // 模拟选中文件：直接设置组件内部状态
      const vm = wrapper.vm as any
      // 调用组件暴露的 onFileChange（或类似）方法
      if (typeof vm.handleFileChange === 'function') {
        vm.handleFileChange({ raw: new File(['x'], 'test.jpg'), name: 'test.jpg' })
      } else if (vm.selectedFiles) {
        vm.selectedFiles.push({ name: 'test.jpg', raw: new File(['x'], 'test.jpg') })
      }
      await flushPromises()
      await wrapper.vm.$nextTick()

      const buttons = wrapper.findAll('button')
      const recognizeBtn = buttons.find(b => b.text().includes('识别'))
      expect(recognizeBtn!.attributes('disabled')).toBeUndefined()
    })
  })

  describe('识别调用', () => {
    it('test_click_recognize_calls_api_with_formdata', async () => {
      const mockResponse = {
        success: true,
        total: 1,
        created: 1,
        skipped_duplicates: 0,
        failed: 0,
        results: [
          { filename: 'test.jpg', map_id: 1, title: '测试地图', confidence: 0.85, status: 'created', error: null }
        ]
      }
      mockApi.post.mockResolvedValue(mockResponse as any)

      const wrapper = mountComponent()
      const vm = wrapper.vm as any
      // 模拟选中文件
      const testFile = new File(['fake-image'], 'test.jpg', { type: 'image/jpeg' })
      if (typeof vm.handleFileChange === 'function') {
        vm.handleFileChange({ raw: testFile, name: 'test.jpg' })
      } else if (vm.selectedFiles) {
        vm.selectedFiles.push({ name: 'test.jpg', raw: testFile })
      }
      await flushPromises()

      // 点击识别按钮
      const buttons = wrapper.findAll('button')
      const recognizeBtn = buttons.find(b => b.text().includes('识别'))
      await recognizeBtn!.trigger('click')
      await flushPromises()

      // 验证 API 调用
      expect(mockApi.post).toHaveBeenCalled()
      const callArgs = mockApi.post.mock.calls[0]
      expect(callArgs[0]).toBe('/api/ai/upload-recognize/')
      // 第二个参数应该是 FormData
      expect(callArgs[1]).toBeInstanceOf(FormData)
    })
  })

  describe('结果展示', () => {
    it('test_success_shows_results_summary', async () => {
      const mockResponse = {
        success: true,
        total: 3,
        created: 2,
        skipped_duplicates: 1,
        failed: 0,
        results: [
          { filename: 'a.jpg', map_id: 1, title: 'A', confidence: 0.9, status: 'created', error: null },
          { filename: 'b.jpg', map_id: 2, title: 'B', confidence: 0.7, status: 'created', error: null },
          { filename: 'c.jpg', map_id: null, title: '', confidence: 0.5, status: 'skipped_duplicate', error: '重复' }
        ]
      }
      mockApi.post.mockResolvedValue(mockResponse as any)

      const wrapper = mountComponent()
      const vm = wrapper.vm as any
      const testFile = new File(['x'], 'a.jpg')
      vm.handleFileChange({ raw: testFile, name: 'a.jpg' })
      await flushPromises()

      const buttons = wrapper.findAll('button')
      const recognizeBtn = buttons.find(b => b.text().includes('识别'))
      await recognizeBtn!.trigger('click')
      await flushPromises()
      await wrapper.vm.$nextTick()

      // 校验组件状态（el-table 在 jsdom 下渲染受限，通过组件状态验证业务逻辑）
      const result = vm.result
      expect(result).toBeTruthy()
      expect(result.total).toBe(3)
      expect(result.created).toBe(2)
      expect(result.skipped_duplicates).toBe(1)
      expect(result.failed).toBe(0)
      // recognizing 应回到 false
      expect(vm.recognizing).toBe(false)
    })

    it('test_success_renders_per_file_results', async () => {
      const mockResponse = {
        success: true,
        total: 1,
        created: 1,
        skipped_duplicates: 0,
        failed: 0,
        results: [
          { filename: 'map.jpg', map_id: 42, title: '武汉三镇图', confidence: 0.85, status: 'created', error: null }
        ]
      }
      mockApi.post.mockResolvedValue(mockResponse as any)

      const wrapper = mountComponent()
      const vm = wrapper.vm as any
      const testFile = new File(['x'], 'map.jpg')
      vm.handleFileChange({ raw: testFile, name: 'map.jpg' })
      await flushPromises()

      const buttons = wrapper.findAll('button')
      const recognizeBtn = buttons.find(b => b.text().includes('识别'))
      await recognizeBtn!.trigger('click')
      await flushPromises()
      await wrapper.vm.$nextTick()

      const r = vm.result.results[0]
      expect(r.filename).toBe('map.jpg')
      expect(r.title).toBe('武汉三镇图')
      expect(r.confidence).toBe(0.85)
      expect(r.status).toBe('created')
      expect(r.map_id).toBe(42)
    })

    it('test_api_error_shows_message', async () => {
      mockApi.post.mockRejectedValue({
        response: { data: { error: 'AI服务未配置' } }
      } as any)

      const wrapper = mountComponent()
      const vm = wrapper.vm as any
      const testFile = new File(['x'], 'err.jpg')
      vm.handleFileChange({ raw: testFile, name: 'err.jpg' })
      await flushPromises()

      const buttons = wrapper.findAll('button')
      const recognizeBtn = buttons.find(b => b.text().includes('识别'))
      await recognizeBtn!.trigger('click')
      await flushPromises()
      await wrapper.vm.$nextTick()

      expect(ElMessage.error).toHaveBeenCalled()
      expect(vm.recognizing).toBe(false)
    })
  })

  describe('跳转详情', () => {
    it('test_created_result_links_to_detail', async () => {
      const mockPush = vi.fn()
      ;(useRouter as any).mockReturnValue({ push: mockPush })

      // 直接调用组件的 goToDetail 方法（el-table 渲染受限，跳过 DOM 点击）
      const wrapper = mountComponent()
      const vm = wrapper.vm as any
      vm.goToDetail(42)

      expect(mockPush).toHaveBeenCalledWith('/map/42')
    })
  })
})
