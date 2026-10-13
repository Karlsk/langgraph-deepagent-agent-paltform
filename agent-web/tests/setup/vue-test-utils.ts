/**
 * 全局 VTU 配置：默认把 `router-link` stub 掉。
 *
 * 组件测试普遍 `vi.mock('vue-router')` 而不安装真实路由，未注册的 RouterLink
 * 会在每次渲染打印 "Failed to resolve component"（设计器顶栏 4 个链接 × 画布
 * 高频重渲染 = 单文件上兆字节的 stderr）。
 *
 * 需要真实 RouterLink 行为（href 解析、导航）的 spec 在 mount 时显式传
 * `stubs: { 'router-link': RouterLink }`，局部配置覆盖这里的默认值。
 */
import { shallowRef } from 'vue'
import { NODE_DESCRIPTORS_CONTEXT } from '@/workflow/nodeDescriptorContext'
import { descriptors } from '../fixtures/node-descriptors'
import { config } from '@vue/test-utils'

config.global.stubs['router-link'] = true

// Standalone component tests receive the server-generated snapshot explicitly.
Object.assign(config.global.provide, { [NODE_DESCRIPTORS_CONTEXT as symbol]: shallowRef(descriptors) })
