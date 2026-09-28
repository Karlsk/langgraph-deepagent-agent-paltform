// @vitest-environment happy-dom
/**
 * NodePalette 组件测试（spec-11，S18/S22 修订）：
 * - 验证六种 v2 节点类型与可键盘激活的原生按钮；
 * - 验证 readonly 模式禁用按钮、点击新增节点；
 * - 验证 DEFAULT_CONFIGS.python 只暴露 code（无 entry / sandboxed，§5.1）；
 * - 验证 nextNodeName 纯函数（唯一、递增、填补空缺）。
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { Component } from 'vue'

import NodePalette from '@/views/workflow/canvas/NodePalette.vue'
import { DEFAULT_CONFIGS, nextNodeName, PALETTE_ITEMS } from '@/views/workflow/canvas/nodeCatalog'

function mountPalette(extraProps: Record<string, unknown> = {}) {
  const wrapper = mount(NodePalette as Component, {
    props: {
      ...extraProps,
    },
  })
  return wrapper
}

describe('NodePalette 节点面板', () => {
  it('renders six semantic actions that can receive keyboard focus', () => {
    const wrapper = mountPalette()
    const items = wrapper.findAll('.node-palette__item')
    expect(items).toHaveLength(6)
    items.forEach(item => {
      expect(item.element.tagName).toBe('BUTTON')
      expect(item.attributes('type')).toBe('button')
      expect(item.attributes('draggable')).toBeUndefined()
      expect(item.attributes('disabled')).toBeUndefined()
    })
  })

  it('v2 palette includes all six registered node types', () => {
    const types = PALETTE_ITEMS.map(item => item.type)
    expect(types).toEqual(['llm', 'http', 'python', 'subworkflow', 'react', 'loop'])
  })

  it('DEFAULT_CONFIGS.python uses v2 code/sandboxed', () => {
    expect(Object.keys(DEFAULT_CONFIGS.python!).sort()).toEqual(['code', 'sandboxed'])
    expect(DEFAULT_CONFIGS.python).not.toHaveProperty('entry')
    expect(DEFAULT_CONFIGS.python.sandboxed).toBe(false)
  })

  it('DEFAULT_CONFIGS.subworkflow uses frozen P4 fields', () => {
    expect(DEFAULT_CONFIGS.subworkflow).toEqual({
      workflow_id: '',
      version: null,
      inputs_mapping: {},
      timeout: 600,
    })
  })

  it('DEFAULT_CONFIGS.http only describes transport behavior', () => {
    expect(DEFAULT_CONFIGS.http).not.toHaveProperty('headers')
    expect(DEFAULT_CONFIGS.http.verify_ssl).toBe(false)
  })

  it('readonly=true disables every action', () => {
    const wrapper = mountPalette({ readonly: true })
    const items = wrapper.findAll('.node-palette__item')
    items.forEach(item => {
      expect(item.attributes('disabled')).toBeDefined()
    })
  })

  it('clicking an action emits add-node({ type, position })', async () => {
    const wrapper = mountPalette()
    const httpItem = wrapper.findAll('.node-palette__item')[1]
    
    await httpItem.trigger('click')
    
    expect(wrapper.emitted('add-node')).toHaveLength(1)
    expect(wrapper.emitted('add-node')![0]).toEqual([
      { type: 'http', position: { x: 0, y: 0 } },
    ])
  })

  it('点击 python 项 → emit add-node({ type: "python" })', async () => {
    const wrapper = mountPalette()
    const pythonItem = wrapper.findAll('.node-palette__item')[2]

    await pythonItem.trigger('click')

    expect(wrapper.emitted('add-node')![0]).toEqual([
      { type: 'python', position: { x: 0, y: 0 } },
    ])
  })

  it('点击 subworkflow 项 → emit add-node({ type: "subworkflow" })', async () => {
    const wrapper = mountPalette()
    const subItem = wrapper.findAll('.node-palette__item')[3]

    await subItem.trigger('click')

    expect(wrapper.emitted('add-node')![0]).toEqual([
      { type: 'subworkflow', position: { x: 0, y: 0 } },
    ])
  })

  it('readonly=true → a disabled action cannot emit', () => {
    const wrapper = mountPalette({ readonly: true })
    const llmItem = wrapper.findAll('.node-palette__item')[0]
    
    const disabledButton = llmItem.element as HTMLButtonElement
    disabledButton.click()
    
    expect(wrapper.emitted('add-node')).toBeUndefined()
  })
})

describe('nextNodeName 纯函数', () => {
  it('空列表 → 返回 type_1', () => {
    expect(nextNodeName('llm', [])).toBe('llm_1')
    expect(nextNodeName('http', [])).toBe('http_1')
    expect(nextNodeName('python', [])).toBe('python_1')
    expect(nextNodeName('subworkflow', [])).toBe('subworkflow_1')
  })

  it('已有 type_1 → 返回 type_2', () => {
    expect(nextNodeName('llm', ['llm_1'])).toBe('llm_2')
    expect(nextNodeName('http', ['http_1'])).toBe('http_2')
    expect(nextNodeName('python', ['python_1'])).toBe('python_2')
  })

  it('混合类型 → 仅计数同类型', () => {
    expect(nextNodeName('http', ['llm_1', 'http_1'])).toBe('http_2')
  })

  it('填补空缺 → 返回最小可用编号', () => {
    expect(nextNodeName('llm', ['llm_1', 'llm_3'])).toBe('llm_2')
    expect(nextNodeName('llm', ['llm_2', 'llm_3'])).toBe('llm_1')
  })

  it('连续编号 → 返回下一个', () => {
    expect(nextNodeName('llm', ['llm_1', 'llm_2', 'llm_3'])).toBe('llm_4')
  })
})
