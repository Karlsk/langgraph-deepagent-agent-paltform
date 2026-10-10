<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'

import type { VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import NodeValueFieldsV2 from './NodeValueFieldsV2.vue'
import PromptTextarea from './PromptTextarea.vue'
import { useProviderModels } from '@/composables/useProviderModels'

interface Props {
  config: Record<string, unknown>
  readonly?: boolean
  inputs?: Record<string, unknown>
  definition?: WorkflowDefinitionV2DTO
  catalog?: VariableCatalogDTO | null
  nodeType?: string
}

const props = withDefaults(defineProps<Props>(), {
  readonly: false,
  inputs: () => ({}),
  catalog: null,
  nodeType: 'llm',
})

const emit = defineEmits<{
  'update:config': [config: Record<string, unknown>]
  'update:inputs': [inputs: Record<string, unknown>]
  'draft-validity': [invalid: boolean]
  'draft-change': []
}>()

const { groups, byRef, byModelId, loading, load } = useProviderModels()

const formModel = reactive<Record<string, unknown>>({
  llm_type: props.config.llm_type ?? 'openai',
  model_name: props.config.model_name ?? 'gpt-4o-mini',
  provider_ref: props.config.provider_ref ?? null,
  temperature: props.config.temperature ?? 0.7,
  max_tokens: props.config.max_tokens ?? null,
  top_p: props.config.top_p ?? null,
  max_retries: props.config.max_retries ?? 3,
  retry_base_delay: props.config.retry_base_delay ?? 1,
})

watch(
  () => props.config,
  (newConfig) => {
    formModel.llm_type = newConfig.llm_type ?? 'openai'
    formModel.model_name = newConfig.model_name ?? 'gpt-4o-mini'
    formModel.provider_ref = newConfig.provider_ref ?? null
    formModel.temperature = newConfig.temperature ?? 0.7
    formModel.max_tokens = newConfig.max_tokens ?? null
    formModel.top_p = newConfig.top_p ?? null
    formModel.max_retries = newConfig.max_retries ?? 3
    formModel.retry_base_delay = newConfig.retry_base_delay ?? 1
  },
  { deep: true },
)

function onFieldChange() {
  if (props.readonly) return
  emit('draft-change')
  // 先铺 props.config 再覆盖表单键：避免丢掉表单不认识的既有键
  // （如 nodeCatalog 注入的 base_url_env / extra_params）
  emit('update:config', { ...props.config, ...formModel })
}

const hasProviderRef = computed(
  () => typeof formModel.provider_ref === 'string' && formModel.provider_ref.length > 0,
)

/**
 * 模型下拉的绑定值。
 *
 * getter 三级回填：provider_ref 命中 → 用 model_name 反查 model_id → 都失败则原样
 * 显示 model_name（历史值/手填值不丢）。反查有多个 provider 提供同一 model_id 时，
 * 按 llm_type 消歧。
 * setter 区分「选中目录项」与「手填裸名」两条路径。
 */
const selectedModel = computed<string>({
  get() {
    const ref = formModel.provider_ref
    if (typeof ref === 'string' && ref) return ref
    const modelName = typeof formModel.model_name === 'string' ? formModel.model_name : ''
    if (!modelName) return ''
    const candidates = byModelId.value.get(modelName)
    if (candidates && candidates.length > 0) {
      const match = candidates.find((option) => option.llmType === formModel.llm_type) ?? candidates[0]!
      return match.ref
    }
    return modelName
  },
  set(value: string) {
    const option = byRef.value.get(value)
    if (option) {
      formModel.provider_ref = option.ref
      formModel.model_name = option.modelId
      formModel.llm_type = option.llmType
    } else {
      // 手填（allow-create）或清空：不落 provider_ref，运行时走 env 路径
      formModel.provider_ref = null
      formModel.model_name = value ?? ''
    }
    onFieldChange()
  },
})

const llmTypeOptions = [
  { value: 'openai', label: 'OpenAI' },
  { value: 'anthropic', label: 'Anthropic' },
]

const errors = ref<Record<string, boolean>>({})
function validity(section: string, invalid: boolean): void {
  errors.value[section] = invalid
  emit('draft-validity', Object.values(errors.value).some(Boolean))
}

function setInput(key: string, value: unknown): void {
  if (props.readonly) return
  emit('draft-change')
  emit('update:inputs', { ...props.inputs, [key]: value })
}

const contextInputKeys = computed(() => (props.nodeType === 'react' ? ['messages', 'tools'] : ['messages']))
const contextInputs = computed(() => Object.fromEntries(Object.entries(props.inputs).filter(([key]) => contextInputKeys.value.includes(key))))
const ADVANCED_CONFIG_KEYS = ['base_url', 'base_url_env', 'api_key_env', 'extra_params']
const AGENT_CONFIG_KEYS = ['max_iterations', 'mcp_servers']
const advancedConfig = computed(() => Object.fromEntries(Object.entries(props.config).filter(([key]) => ADVANCED_CONFIG_KEYS.includes(key))))
const agentConfig = computed(() => Object.fromEntries(Object.entries(props.config).filter(([key]) => AGENT_CONFIG_KEYS.includes(key))))
const renderedConfigKeys = computed(() => [...ADVANCED_CONFIG_KEYS, ...(props.nodeType === 'react' ? AGENT_CONFIG_KEYS : [])])

function mergeSection(base: Record<string, unknown>, rendered: string[], next: Record<string, unknown>): Record<string, unknown> {
  const merged = { ...base, ...next }
  for (const key of rendered) if (!Object.hasOwn(next, key)) delete merged[key]
  return merged
}
function mergeInputs(next: Record<string, unknown>): void {
  emit('update:inputs', mergeSection(props.inputs, contextInputKeys.value, next))
}
function mergeConfig(next: Record<string, unknown>): void {
  emit('update:config', mergeSection(props.config, renderedConfigKeys.value, next))
}
function addMessage(): void {
  if (props.readonly) return
  const messages = Array.isArray(props.inputs.messages) ? [...props.inputs.messages] : []
  messages.push({ role: 'user', content: '' })
  setInput('messages', messages)
}

onMounted(() => {
  void load()
})
</script>

<template>
  <div class="llm-node-form">
    <section class="llm-section">
      <h4 class="llm-section__title">模型 <span class="llm-section__required">*</span></h4>
      <el-select
        v-model="selectedModel"
        data-testid="model-select"
        filterable
        clearable
        allow-create
        default-first-option
        :loading="loading"
        :disabled="props.readonly"
        no-data-text="暂无可用模型（请先在 模型管理 页启用 provider 并添加 model）"
        placeholder="选择 provider 下的模型，或输入模型名走环境变量"
        class="llm-node-form__model-select"
      >
        <el-option-group v-for="group in groups" :key="group.providerName" :label="group.providerName">
          <el-option v-for="option in group.options" :key="option.ref" :value="option.ref" :label="option.label">
            <span class="llm-node-form__option-name">{{ option.label }}</span>
            <span class="llm-node-form__option-id">{{ option.modelId }}</span>
          </el-option>
        </el-option-group>
      </el-select>
      <p class="llm-node-form__hint">
        选中 provider 模型后，运行时使用该 provider 的端点与凭据；手填模型名则走
        OPENAI_API_KEY / OPENAI_BASE_URL 环境变量。
      </p>
    </section>

    <section class="llm-section">
      <PromptTextarea
        title="SYSTEM"
        test-id="inputs-system_prompt"
        :model-value="inputs.system_prompt"
        :readonly="readonly"
        :definition="definition"
        :catalog="catalog"
        @update:model-value="setInput('system_prompt', $event)"
        @draft-change="emit('draft-change')"
        @draft-validity="validity('system_prompt', $event)"
      />
      <PromptTextarea
        title="USER"
        test-id="inputs-user_prompt"
        :model-value="inputs.user_prompt"
        :readonly="readonly"
        :definition="definition"
        :catalog="catalog"
        @update:model-value="setInput('user_prompt', $event)"
        @draft-change="emit('draft-change')"
        @draft-validity="validity('user_prompt', $event)"
      />
      <button data-testid="llm-add-message" type="button" class="app-btn app-btn--secondary" :disabled="readonly" @click="addMessage">+ 添加消息</button>
    </section>

    <details class="llm-section" data-testid="llm-context-section">
      <summary>上下文（messages / tools · JSON）</summary>
      <NodeValueFieldsV2
        :model-value="contextInputs"
        :keys="contextInputKeys"
        section="inputs"
        :node-type="nodeType"
        :readonly="readonly"
        :definition="definition"
        :catalog="catalog"
        @update:model-value="mergeInputs"
        @draft-validity="validity('messages', $event)"
        @draft-change="emit('draft-change')"
      />
    </details>

    <details v-if="nodeType === 'react'" class="llm-section" data-testid="llm-agent-section">
      <summary>Agent 参数（max_iterations / mcp_servers · JSON）</summary>
      <NodeValueFieldsV2
        :model-value="agentConfig"
        :keys="AGENT_CONFIG_KEYS"
        section="config"
        :node-type="nodeType"
        :readonly="readonly"
        @update:model-value="mergeConfig"
        @draft-validity="validity('agent', $event)"
        @draft-change="emit('draft-change')"
      />
    </details>

    <details class="llm-section" data-testid="llm-params-section">
      <summary>模型参数</summary>
      <div class="llm-section__grid" :class="{ 'is-readonly': readonly }">
        <label>LLM 类型
          <el-select
            v-model="formModel.llm_type"
            data-testid="llm-type-select"
            :disabled="props.readonly || hasProviderRef"
            @change="onFieldChange"
          >
            <el-option v-for="opt in llmTypeOptions" :key="opt.value" :value="opt.value" :label="opt.label" />
          </el-select>
        </label>
        <p v-if="hasProviderRef" class="llm-node-form__hint">由所选 provider 决定，不可单独修改。</p>
        <label>Temperature
          <el-input-number v-model="formModel.temperature" :min="0" :max="2" :step="0.1" :precision="1" :disabled="props.readonly" @change="onFieldChange" />
        </label>
        <label>Max tokens
          <el-input-number v-model="formModel.max_tokens" :min="0" :step="256" :disabled="props.readonly" @change="onFieldChange" />
        </label>
        <label>Top p
          <el-input-number v-model="formModel.top_p" :min="0" :max="1" :step="0.05" :precision="2" :disabled="props.readonly" @change="onFieldChange" />
        </label>
      </div>
    </details>

    <section class="llm-section">
      <h4 class="llm-section__title">失败时重试</h4>
      <div class="llm-section__grid" :class="{ 'is-readonly': readonly }">
        <label>最大重试次数
          <el-input-number v-model="formModel.max_retries" :min="0" :step="1" :precision="0" :disabled="props.readonly" @change="onFieldChange" />
        </label>
        <label>重试基础延迟（秒）
          <el-input-number v-model="formModel.retry_base_delay" :min="0" :step="0.5" :precision="1" :disabled="props.readonly" @change="onFieldChange" />
        </label>
      </div>
    </section>

    <details class="llm-section" data-testid="llm-advanced-section">
      <summary>高级（端点与凭据）</summary>
      <NodeValueFieldsV2
        :model-value="advancedConfig"
        :keys="ADVANCED_CONFIG_KEYS"
        section="config"
        :node-type="nodeType"
        :readonly="readonly"
        @update:model-value="mergeConfig"
        @draft-validity="validity('advanced', $event)"
        @draft-change="emit('draft-change')"
      />
    </details>
  </div>
</template>

<style scoped>
.llm-node-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.llm-section {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px;
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-md);
  background: var(--color-bg-surface);
}

.llm-section__title {
  margin: 0;
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-secondary);
}

.llm-section__required { color: var(--color-danger-600); }

.llm-section summary {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-secondary);
  cursor: pointer;
}

.llm-section__grid {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.llm-section__grid label {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.llm-node-form__model-select {
  width: 100%;
}

.llm-node-form__hint {
  font-size: 12px;
  line-height: 1.4;
  margin: 0;
  color: var(--color-text-tertiary);
}

/* el-select option 自定义渲染：左侧模型名、右侧 model_id */
.llm-node-form__option-name {
  font-family: var(--app-font-mono, monospace);
}

.llm-node-form__option-id {
  float: right;
  color: var(--color-text-tertiary);
  font-size: 12px;
}
</style>
