import type { McpServerRow } from '@/api/mcp'
import type { SkillRow } from '@/api/assets'
import type { SubAgentRow } from '@/api/subagents'
export const mcpRow = (extra: Partial<McpServerRow> = {}): McpServerRow => ({ name:'mcp-demo',transport:'stdio',command:'SECRET_COMMAND',args:['SECRET_ARGS'],env:{TOKEN:'SECRET_ENV'},url:null,headers:{TOKEN:'SECRET_HEADER'},enabled:true,description:'Safe description',content_hash:'hash1',created_by:'fake',...extra })
export const skillRow = (extra: Partial<SkillRow> = {}): SkillRow => ({name:'skill-demo',description:'Skill description',content_hash:'hash1',version:2,created_by:'fake',...extra})
export const subagentRow = (extra: Partial<SubAgentRow> = {}): SubAgentRow => ({name:'agent-demo',description:'Role description',when_to_use:'Delegate deliberately',system_prompt:'SECRET_PROMPT',allowed_tools:null,mcp_server_names:[],model:null,max_turns:null,skill_names:null,content_hash:'hash1',version:2,created_by:'fake',...extra})
