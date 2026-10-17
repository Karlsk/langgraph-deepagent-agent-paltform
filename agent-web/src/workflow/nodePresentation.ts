import type { NodeV2DTO } from './v2Model'
import type { CanvasExecution } from './v2RunOverlay'

function literal(value: unknown): string {
  return typeof value === 'string' && !value.includes('${') ? value.trim() : ''
}
/** Card metadata is an allowlist. Never serialize arbitrary inputs, config or execution values. */
export function nodeSummary(node: NodeV2DTO): string {
  const config = node.config
  if (node.type === 'llm' || node.type === 'react') return literal(config.provider_ref) || literal(config.model_name) || '模型未配置'
  if (node.type === 'http') {
    const method = literal(node.inputs.method).toUpperCase()
    const label = ['GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS', 'TRACE', 'CONNECT'].includes(method) ? method : '动态方法'
    const raw = literal(node.inputs.url)
    let address = node.inputs.url == null ? '地址未配置' : '动态或不可用地址'
    if (raw) {
      try {
        const url = new URL(raw)
        if (url.protocol === 'http:' || url.protocol === 'https:') address = `${url.origin}/…`
      } catch { /* Invalid or dynamic values have no safe URL preview. */ }
    }
    return `${label} · ${address}`
  }
  if (node.type === 'python') return typeof config.code === 'string' ? `Python 代码 · ${config.code ? config.code.split(/\r?\n/).length : 0} 行` : 'Python 代码未配置'
  if (node.type === 'subworkflow') return `${literal(config.workflow_id) || '子流未配置'} · ${typeof config.version === 'number' && Number.isInteger(config.version) && config.version > 0 ? `pin v${config.version}` : '未钉选'}`
  if (node.type === 'loop') {
    const mode = config.parallel === true ? '并行 foreach' : config.while != null ? 'while' : 'foreach'
    const members = Array.isArray(config.body) ? config.body.filter(item => typeof item === 'string').length : 0
    return `${mode} · ${members} 个成员 · 上限 ${typeof config.max_iterations === 'number' ? config.max_iterations : '未设置'}`
  }
  if (node.type === 'output') return Object.keys(node.inputs).length ? `结果 · ${Object.keys(node.inputs).join('、')}` : '尚未配置结果字段'
  return '扩展节点'
}
export function executionSummary(instances: readonly CanvasExecution[]): { total: number; failed: number; running: number; success: number; other: number } {
  const result = { total: instances.length, failed: 0, running: 0, success: 0, other: 0 }
  for (const instance of instances) {
    if (instance.status === 'failed') result.failed++
    else if (instance.status === 'running') result.running++
    else if (instance.status === 'success') result.success++
    else result.other++
  }
  return result
}
