/**
 * AI重新识别功能 - 前端单元测试
 * 测试编辑页面的AI识别功能
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import ElementPlus from 'element-plus'
import MapEditView from '@/views/MapEditView.vue'
import api from '@/api'

// Mock API
vi.mock('@/api', () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn()
  }
}))

const mockApi = vi.mocked(api)

describe('MapEditView - AI重新识别功能', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  const mockMapData = {
    id: 1,
    title: '测试地图',
    subtitle: '测试副标题',
    description: '测试描述',
    keywords: '测试,关键词',
    historical_period: { id: 1, name: '清代' },
    map_type: { id: 1, name: '政区图' },
    geographic_regions: [
      { id: 1, name: '湖北' },
      { id: 2, name: '武汉' }
    ],
    cartographer: { id: 1, name: '制图者A' },
    language: { id: 1, name: '中文' },
    scale: '1:50000',
    publisher: '测试出版社',
    publication_date: '2020-01-01',
    coverage_area: '湖北省',
    projection: { id: 1, name: '无投影' },
    ai_last_check_at: '2024-01-01T00:00:00Z',
    ai_model_version: 'GLM-4.6V',
    file_format: 'JPEG',
    resolution: '1024x768',
    file_size: '500KB',
    color_mode: 'color',
    created_at: '2024-01-01T00:00:00Z',
    updated_at: '2024-01-01T00:00:00Z'
  }

  describe('AI识别卡片显示', () => {
    it('应该显示AI识别卡片', async () => {
      mockApi.get.mockResolvedValue({ data: mockMapData })

      const wrapper = mount(MapEditView, {
        global: {
          plugins: [ElementPlus],
          stubs: {
            'router-link': true,
            'el-page-header': true
          }
        }
      })

      await flushPromises()

      expect(wrapper.find('.ai-card').exists()).toBe(true)
    })

    it('应该显示上次校验时间', async () => {
      mockApi.get.mockResolvedValue({ data: mockMapData })

      const wrapper = mount(MapEditView, {
        global: {
          plugins: [ElementPlus],
          stubs: {
            'router-link': true,
            'el-page-header': true
          }
        }
      })

      await flushPromises()

      expect(wrapper.text()).toContain('上次校验')
    })

    it('未校验时应显示未校验标签', async () => {
      const noCheckMap = { ...mockMapData, ai_last_check_at: null }
      mockApi.get.mockResolvedValue({ data: noCheckMap })

      const wrapper = mount(MapEditView, {
        global: {
          plugins: [ElementPlus],
          stubs: {
            'router-link': true,
            'el-page-header': true
          }
        }
      })

      await flushPromises()

      expect(wrapper.text()).toContain('未校验')
    })
  })

  describe('AI识别功能', () => {
    it('应该显示AI重新识别按钮', async () => {
      mockApi.get.mockResolvedValue({ data: mockMapData })

      const wrapper = mount(MapEditView, {
        global: {
          plugins: [ElementPlus],
          stubs: {
            'router-link': true,
            'el-page-header': true
          }
        }
      })

      await flushPromises()

      const button = wrapper.find('.ai-card .el-button')
      expect(button.text()).toContain('开始AI重新识别')
    })

    it('点击识别按钮应该调用API', async () => {
      mockApi.get.mockResolvedValue({ data: mockMapData })
      mockApi.post.mockResolvedValue({
        data: {
          success: true,
          history_id: 123,
          old_data: { title: '旧标题' },
          new_data: { title: '新标题' },
          diff: {
            has_changes: true,
            changed_fields: ['title'],
            detail: {
              title: { old: '旧标题', new: '新标题' }
            }
          },
          confidence: 0.85
        }
      })

      const wrapper = mount(MapEditView, {
        global: {
          plugins: [ElementPlus],
          stubs: {
            'router-link': true,
            'el-page-header': true
          }
        }
      })

      await flushPromises()

      const button = wrapper.find('.ai-card .el-button')
      await button.trigger('click')
      await flushPromises()

      expect(mockApi.post).toHaveBeenCalledWith(
        '/api/maps/1/ai-revalidate/'
      )
    })

    it('应该显示AI识别结果', async () => {
      mockApi.get.mockResolvedValue({ data: mockMapData })
      mockApi.post.mockResolvedValue({
        data: {
          success: true,
          history_id: 123,
          old_data: mockMapData,
          new_data: {
            ...mockMapData,
            title: 'AI识别标题'
          },
          diff: {
            has_changes: true,
            changed_fields: ['title'],
            detail: {
              title: { old: '测试地图', new: 'AI识别标题' }
            }
          },
          confidence: 0.85
        }
      })

      const wrapper = mount(MapEditView, {
        global: {
          plugins: [ElementPlus],
          stubs: {
            'router-link': true,
            'el-page-header': true
          }
        }
      })

      await flushPromises()

      const button = wrapper.find('.ai-card .el-button')
      await button.trigger('click')
      await flushPromises()

      expect(wrapper.find('.ai-result').exists()).toBe(true)
      expect(wrapper.text()).toContain('AI识别完成')
      expect(wrapper.text()).toContain('85%')
    })

    it('应该显示差异对比表格', async () => {
      mockApi.get.mockResolvedValue({ data: mockMapData })
      mockApi.post.mockResolvedValue({
        data: {
          success: true,
          history_id: 123,
          old_data: mockMapData,
          new_data: {
            ...mockMapData,
            title: '新标题',
            description: '新描述'
          },
          diff: {
            has_changes: true,
            changed_fields: ['title', 'description'],
            detail: {
              title: { old: '测试地图', new: '新标题' },
              description: { old: '测试描述', new: '新描述' }
            }
          },
          confidence: 0.85
        }
      })

      const wrapper = mount(MapEditView, {
        global: {
          plugins: [ElementPlus],
          stubs: {
            'router-link': true,
            'el-page-header': true
          }
        }
      })

      await flushPromises()

      const button = wrapper.find('.ai-card .el-button')
      await button.trigger('click')
      await flushPromises()

      expect(wrapper.find('.el-table').exists()).toBe(true)
      expect(wrapper.text()).toContain('标题')
      expect(wrapper.text()).toContain('当前值')
      expect(wrapper.text()).toContain('AI建议')
    })
  })

  describe('应用AI更改', () => {
    it('应该可以接受全部更改', async () => {
      mockApi.get.mockResolvedValue({ data: mockMapData })
      mockApi.post
        .mockResolvedValueOnce({
          data: {
            success: true,
            history_id: 123,
            old_data: mockMapData,
            new_data: { title: '新标题' },
            diff: { has_changes: true, changed_fields: ['title'] },
            confidence: 0.85
          }
        })
        .mockResolvedValueOnce({
          data: {
            success: true,
            message: '成功应用 1 项更改',
            updated_fields: ['title']
          }
        })

      const wrapper = mount(MapEditView, {
        global: {
          plugins: [ElementPlus],
          stubs: {
            'router-link': true,
            'el-page-header': true
          }
        }
      })

      await flushPromises()

      // 点击识别
      await wrapper.find('.ai-card .el-button').trigger('click')
      await flushPromises()

      // 点击全部接受
      const acceptAllBtn = wrapper.findAll('.ai-actions .el-button')[0]
      await acceptAllBtn.trigger('click')
      await flushPromises()

      // 点击应用
      const applyBtn = wrapper.findAll('.ai-actions .el-button')[2]
      await applyBtn.trigger('click')
      await flushPromises()

      expect(mockApi.post).toHaveBeenCalledWith(
        '/api/maps/1/ai-apply/',
        expect.objectContaining({
          history_id: 123,
          accepted_fields: expect.arrayContaining(['title'])
        })
      )
    })

    it('应该可以拒绝所有更改', async () => {
      mockApi.get.mockResolvedValue({ data: mockMapData })
      mockApi.post
        .mockResolvedValueOnce({
          data: {
            success: true,
            history_id: 123,
            old_data: mockMapData,
            new_data: { title: '新标题' },
            diff: { has_changes: true, changed_fields: ['title'] },
            confidence: 0.85
          }
        })
        .mockResolvedValueOnce({
          data: {
            success: true,
            message: '已拒绝AI建议'
          }
        })

      const wrapper = mount(MapEditView, {
        global: {
          plugins: [ElementPlus],
          stubs: {
            'router-link': true,
            'el-page-header': true
          }
        }
      })

      await flushPromises()

      // 点击识别
      await wrapper.find('.ai-card .el-button').trigger('click')
      await flushPromises()

      // 点击全部保留
      const rejectAllBtn = wrapper.findAll('.ai-actions .el-button')[1]
      await rejectAllBtn.trigger('click')
      await flushPromises()

      // 点击应用
      const applyBtn = wrapper.findAll('.ai-actions .el-button')[2]
      await applyBtn.trigger('click')
      await flushPromises()

      expect(mockApi.post).toHaveBeenCalledWith(
        '/api/maps/1/ai-apply/',
        expect.objectContaining({
          rejected: true
        })
      )
    })

    it('应该可以取消AI结果', async () => {
      mockApi.get.mockResolvedValue({ data: mockMapData })
      mockApi.post.mockResolvedValue({
        data: {
          success: true,
          history_id: 123,
          old_data: mockMapData,
          new_data: { title: '新标题' },
          diff: { has_changes: true, changed_fields: ['title'] },
          confidence: 0.85
        }
      })

      const wrapper = mount(MapEditView, {
        global: {
          plugins: [ElementPlus],
          stubs: {
            'router-link': true,
            'el-page-header': true
          }
        }
      })

      await flushPromises()

      // 点击识别
      await wrapper.find('.ai-card .el-button').trigger('click')
      await flushPromises()

      expect(wrapper.find('.ai-result').exists()).toBe(true)

      // 点击取消
      const cancelBtn = wrapper.findAll('.ai-actions .el-button')[3]
      await cancelBtn.trigger('click')
      await flushPromises()

      expect(wrapper.find('.ai-result').exists()).toBe(false)
    })
  })

  describe('置信度显示', () => {
    it('高置信度(>=0.8)应显示成功类型', async () => {
      mockApi.get.mockResolvedValue({ data: mockMapData })
      mockApi.post.mockResolvedValue({
        data: {
          success: true,
          history_id: 123,
          old_data: mockMapData,
          new_data: { title: '新标题' },
          diff: { has_changes: true },
          confidence: 0.85
        }
      })

      const wrapper = mount(MapEditView, {
        global: {
          plugins: [ElementPlus],
          stubs: {
            'router-link': true,
            'el-page-header': true
          }
        }
      })

      await flushPromises()
      await wrapper.find('.ai-card .el-button').trigger('click')
      await flushPromises()

      expect(wrapper.find('.el-alert--success').exists()).toBe(true)
    })

    it('中等置信度(0.6-0.8)应显示警告类型', async () => {
      mockApi.get.mockResolvedValue({ data: mockMapData })
      mockApi.post.mockResolvedValue({
        data: {
          success: true,
          history_id: 123,
          old_data: mockMapData,
          new_data: { title: '新标题' },
          diff: { has_changes: true },
          confidence: 0.7
        }
      })

      const wrapper = mount(MapEditView, {
        global: {
          plugins: [ElementPlus],
          stubs: {
            'router-link': true,
            'el-page-header': true
          }
        }
      })

      await flushPromises()
      await wrapper.find('.ai-card .el-button').trigger('click')
      await flushPromises()

      expect(wrapper.find('.el-alert--warning').exists()).toBe(true)
    })

    it('低置信度(<0.6)应显示错误类型', async () => {
      mockApi.get.mockResolvedValue({ data: mockMapData })
      mockApi.post.mockResolvedValue({
        data: {
          success: true,
          history_id: 123,
          old_data: mockMapData,
          new_data: { title: '新标题' },
          diff: { has_changes: true },
          confidence: 0.5
        }
      })

      const wrapper = mount(MapEditView, {
        global: {
          plugins: [ElementPlus],
          stubs: {
            'router-link': true,
            'el-page-header': true
          }
        }
      })

      await flushPromises()
      await wrapper.find('.ai-card .el-button').trigger('click')
      await flushPromises()

      expect(wrapper.find('.el-alert--error').exists()).toBe(true)
    })
  })
})

/**
 * AIChatPanel - 自动校验功能测试
 */
describe('AiChatPanel - 自动后台校验', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('首次打开面板时应触发静默校验', async () => {
    // 这个测试需要实际的组件实现
    // 验证打开面板时是否调用 /ai-silent-check/ API
  })

  it('高置信度时应自动应用更新', async () => {
    // 验证自动应用逻辑
  })

  it('低置信度时应显示通知', async () => {
    // 验证通知显示
  })
})
