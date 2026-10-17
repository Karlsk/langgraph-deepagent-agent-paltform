import type { AgentAppRow } from '@/api/agentapps'

export function appRow(overrides: Partial<AgentAppRow> = {}): AgentAppRow {
  return {
    id: 1, name: 'app-1', system_prompt: 'private-system-prompt-marker',
    allowed_tools: null, mcp_server_names: [], model: null, skill_names: [], subagent_names: [],
    interrupt_on: {}, permission_preset: null, permission_group_id: null, engine: 'deepagents',
    workflow_id: null, workflow_version: null, status: 'draft', published_hash: null,
    agent_dir: null, workspace_hash: null, agent_workspace_status: 'pending', version: 1, created_by: null,
    ...overrides,
  }
}
