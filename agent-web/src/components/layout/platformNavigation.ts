export interface PlatformDestination { label: string; path: string }
export interface PlatformNavigationGroup { label: string; items: PlatformDestination[] }
export const platformNavigation: PlatformNavigationGroup[] = [
  { label: '对话', items: [{ label: '对话', path: '/chat' }] },
  { label: '应用与工作流', items: [{ label: 'AgentApp 总览', path: '/agentapp' }, { label: '工作流管理', path: '/workflow' }, { label: 'Agent 管理', path: '/agent' }] },
  { label: '资源', items: [{ label: '子代理管理', path: '/subagent' }, { label: '技能管理', path: '/skill' }, { label: 'MCP 管理', path: '/mcp' }, { label: '活跃提供商', path: '/llm' }, { label: '提供商回收站', path: '/llm/trash' }] },
  { label: '系统设置', items: [{ label: '权限组管理', path: '/settings/permission-groups' }, { label: '配置迁移', path: '/bundle' }] },
]
