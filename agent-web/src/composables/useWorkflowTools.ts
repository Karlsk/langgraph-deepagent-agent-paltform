import { onMounted, onScopeDispose, ref } from 'vue'
import { listMcpServers, listToolCatalog } from '@/api/mcp'
import type { ToolCatalogEntry } from '@/api/mcp'

/** Keep only selection metadata; credentials and connection details never enter form state. */
export function useWorkflowTools() {
  const servers = ref<{ name: string; enabled: boolean }[]>([])
  const tools = ref<ToolCatalogEntry[]>([])
  const serversAvailable = ref(false)
  const toolsAvailable = ref(false)
  const loading = ref(false)
  let generation = 0
  async function refresh(): Promise<void> {
    const request = ++generation
    loading.value = true
    serversAvailable.value = false
    toolsAvailable.value = false
    const [serverResult, toolResult] = await Promise.allSettled([listMcpServers(), listToolCatalog()])
    if (request !== generation) return
    if (serverResult.status === 'fulfilled' && Array.isArray(serverResult.value) && serverResult.value.every(row => row && typeof row.name === 'string' && typeof row.enabled === 'boolean')) {
      servers.value = serverResult.value.map(({ name, enabled }) => ({ name, enabled }))
      serversAvailable.value = true
    }
    if (toolResult.status === 'fulfilled' && Array.isArray(toolResult.value) && toolResult.value.every(row => row && typeof row.name === 'string' && (row.source === 'builtin' || (row.source === 'mcp' && typeof row.server === 'string')))) {
      tools.value = toolResult.value.map(({ name, source, server }) => ({ name, source, server: server ?? null }))
      toolsAvailable.value = true
    }
    loading.value = false
  }
  onMounted(refresh)
  onScopeDispose(() => { generation++ })
  return { servers, tools, serversAvailable, toolsAvailable, loading, refresh }
}
