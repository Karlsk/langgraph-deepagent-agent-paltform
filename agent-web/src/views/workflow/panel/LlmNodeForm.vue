<script setup lang="ts">
import { computed, inject, onMounted, reactive, ref, watch } from 'vue'

import type { FieldDefDTO, VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import NodeValueFieldsV2 from './NodeValueFieldsV2.vue'
import PromptTextarea from './PromptTextarea.vue'
import FieldDefEditor from './FieldDefEditor.vue'
import MessageRowsEditor from './MessageRowsEditor.vue'
import BoundValueField from './BoundValueField.vue'
import { WORKFLOW_FIELD_CONTEXT } from '@/workflow/fieldDrafts'
import { generationOutputImpact } from '@/workflow/generationOutputImpact'
import { businessFieldView, llmGenerationOutputs } from '@/workflow/nodeDescriptors'
import { useNodeDescriptorContext } from '@/composables/useNodeDescriptors'
import { useProviderModels } from '@/composables/useProviderModels'

interface Props {
  config: Record<string, unknown>
  readonly?: boolean
  inputs?: Record<string, unknown>
  definition?: WorkflowDefinitionV2DTO
  catalog?: VariableCatalogDTO | null
  nodeType?: string
  nodeKey?: string
  showAgentSettings?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  readonly: false,
  inputs: () => ({}),
  catalog: null,
  nodeType: 'llm',
  showAgentSettings: true,
})

const emit = defineEmits<{
  'update:config': [config: Record<string, unknown>]
  'update:inputs': [inputs: Record<string, unknown>]
  'draft-validity': [invalid: boolean]
  'draft-change': []
}>()

const { groups, byRef, loading, error, load } = useProviderModels()

const formModel = reactive<Record<string, unknown>>({
  llm_type: props.config.llm_type ?? 'openai',
  model_name: props.config.model_name ?? 'gpt-4o-mini',
  provider_ref: props.config.provider_ref ?? null,
  temperature: props.config.temperature,
  max_tokens: props.config.max_tokens,
  top_p: props.config.top_p,
  max_retries: props.config.max_retries ?? 3,
  retry_base_delay: props.config.retry_base_delay ?? 1,
})

watch(
  () => props.config,
  (newConfig) => {
    formModel.llm_type = newConfig.llm_type ?? 'openai'
    formModel.model_name = newConfig.model_name ?? 'gpt-4o-mini'
    formModel.provider_ref = newConfig.provider_ref ?? null
    formModel.temperature = newConfig.temperature
    formModel.max_tokens = newConfig.max_tokens
    formModel.top_p = newConfig.top_p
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
  const config = { ...props.config, ...formModel }
  for (const key of ['temperature', 'max_tokens', 'top_p']) if (config[key] === undefined || config[key] === null) delete config[key]
  emit('update:config', config)
}

const editorContext = inject(WORKFLOW_FIELD_CONTEXT, null)
const currentNodeKey = computed(() => props.nodeKey ?? editorContext?.nodeKey.value ?? '')
const modeImpact = computed(() => props.definition && currentNodeKey.value ? generationOutputImpact(props.definition, currentNodeKey.value, outputMode.value === 'structured' ? 'text' : 'structured') : [])
const structuredAvailable = computed(() => props.nodeType === 'llm' && props.definition?.kind === 'task')
const outputMode = computed(() => props.config.output_mode ?? 'text')
const descriptors = useNodeDescriptorContext()
const alternateOutputs = computed(() => llmGenerationOutputs({ ...props.config, output_mode: outputMode.value === 'structured' ? 'text' : 'structured' }, descriptors.value))
const schemaView = computed(() => businessFieldView(props.config, descriptors.value))
const schemaValid = computed(() => schemaView.value !== null)
const businessSchema = computed(() => schemaView.value ?? [])
function mode(value: string): void {
  if (props.readonly || !structuredAvailable.value || errors.value.schema) return
  emit('draft-change')
  emit('update:config', { ...props.config, output_mode: value })
}
function schema(fields: FieldDefDTO[]): void {
  if (props.readonly || !structuredAvailable.value) return
  emit('draft-change')
  emit('update:config', { ...props.config, business_schema: fields })
}
const samplingFields = [{ key: 'temperature', type: 'float', label: 'Temperature' }, { key: 'max_tokens', type: 'int', label: 'Max tokens' }, { key: 'top_p', type: 'float', label: 'Top p' }] as const
const retryFields = [{ key: 'max_retries', type: 'int', label: '最大重试次数' }, { key: 'retry_base_delay', type: 'float', label: '重试基础延迟（秒）' }] as const
function configField(key: string, value: unknown): void { if (!props.readonly) { emit('draft-change'); emit('update:config', { ...props.config, [key]: value }) } }
function clearConfig(key: string): void { if (!props.readonly) { const config = { ...props.config }; delete config[key]; emit('draft-change'); emit('update:config', config) } }
const hasProviderRef = computed(
  () => typeof formModel.provider_ref === 'string' && formModel.provider_ref.length > 0,
)

/**
 * 模型下拉的绑定值。
 *
 * getter 仅使用已存 provider_ref；裸 model_name 始终表示环境路径。
 * 目录同名模型和异步刷新都不能替用户创建绑定。
 * setter 区分「选中目录项」与「手填裸名」两条路径。
 */
const selectedModel = computed<string>({
  get() {
    const ref = formModel.provider_ref
    if (typeof ref === 'string' && ref) return ref
    const modelName = typeof formModel.model_name === 'string' ? formModel.model_name : ''
    if (!modelName) return ''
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

const contextInputKeys = computed(() => (props.nodeType === 'react' ? ['tools'] : []))
const contextInputs = computed(() => Object.fromEntries(Object.entries(props.inputs).filter(([key]) => contextInputKeys.value.includes(key))))
const ADVANCED_CONFIG_KEYS = ['base_url', 'base_url_env', 'api_key_env', 'extra_params']
const AGENT_CONFIG_KEYS = ['max_iterations', 'mcp_servers']
const advancedConfig = computed(() => Object.fromEntries(Object.entries(props.config).filter(([key]) => ADVANCED_CONFIG_KEYS.includes(key))))
const agentConfig = computed(() => Object.fromEntries(Object.entries(props.config).filter(([key]) => AGENT_CONFIG_KEYS.includes(key))))

function mergeSection(base: Record<string, unknown>, rendered: string[], next: Record<string, unknown>): Record<string, unknown> {
  const merged = { ...base, ...next }
  for (const key of rendered) if (!Object.hasOwn(next, key)) delete merged[key]
  return merged
}
function mergeInputs(next: Record<string, unknown>): void {
  emit('update:inputs', mergeSection(props.inputs, contextInputKeys.value, next))
}
function mergeConfig(keys: string[], next: Record<string, unknown>): void {
  emit('update:config', mergeSection(props.config, keys, next))
}
function clearMessages(): void {
  if (props.readonly) return
  const inputs = { ...props.inputs }; delete inputs.messages
  emit('draft-change'); emit('update:inputs', inputs)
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
      <p data-testid="model-binding-status" class="llm-node-form__hint">{{ hasProviderRef ? `Provider：${formModel.provider_ref}` : '环境配置' }}</p>
      <p v-if="error" class="llm-node-form__hint">模型目录加载失败 <button type="button" class="app-btn app-btn--secondary" :disabled="loading" @click="load(true)">重试</button></p>
      <p class="llm-node-form__hint">
        选中 provider 模型后，运行时使用该 provider 的端点与凭据；手填模型名则走
        OPENAI_API_KEY / OPENAI_BASE_URL 环境变量。
      </p>
    </section>

    <section class="llm-section">
      <PromptTextarea
        title="SYSTEM"
        test-id="inputs-system_prompt" :field-path="['inputs', 'system_prompt']"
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
        test-id="inputs-user_prompt" :field-path="['inputs', 'user_prompt']"
        :model-value="inputs.user_prompt"
        :readonly="readonly"
        :definition="definition"
        :catalog="catalog"
        @update:model-value="setInput('user_prompt', $event)"
        @draft-change="emit('draft-change')"
        @draft-validity="validity('user_prompt', $event)"
      />

    </section>

    <MessageRowsEditor :model-value="inputs.messages" :owner="currentNodeKey ? { nodeKey: currentNodeKey, fieldPath: ['inputs', 'messages'] } : undefined" :definition="definition" :catalog="catalog" :readonly="readonly" @update:model-value="setInput('messages', $event)" @clear="clearMessages" @draft-validity="validity('messages', $event)" @draft-change="emit('draft-change')" />

    <section v-if="structuredAvailable" class="llm-section">
      <p data-testid="llm-mode-output-preview">切换后生成的输出：{{ alternateOutputs?.map(field => `${field.key}: ${field.type}`).join('，') ?? '尚未取得有效契约，请加载节点配置并修正业务声明' }}。已填写的业务 schema 保留；手写输出冲突以预检结果为准。</p>
      <p v-if="modeImpact.length" data-testid="llm-mode-impact" role="status">切换到{{ outputMode === 'structured' ? 'text' : 'structured' }}会改变以下来源；引用保留，请修正后预检：{{ modeImpact.join('；') }}</p>
      <label>输出模式 <select data-testid="llm-output-mode" :value="outputMode" :disabled="readonly || errors.schema" @change="mode(($event.target as HTMLSelectElement).value)">
        <option value="text">文本</option><option value="structured">结构化业务结果</option>
      </select></label>
      <div v-if="outputMode === 'structured'" data-testid="llm-business-schema">
        <p>声明 result 的业务字段；模型身份和 token 统计由系统提供。result 包装计入三层字段深度。</p>
        <FieldDefEditor v-if="schemaValid" :model-value="businessSchema" path="business-" :depth="2" :field-path="['config', 'business_schema']" :readonly="readonly" @update:model-value="schema" @draft-validity="validity('schema', $event)" />
        <p v-else role="alert">业务字段声明形状无效；原文已保留，请在节点 JSON 中修正。</p>
        <p v-if="!businessSchema.length" role="alert">结构化模式至少需要一个业务字段。</p>
      </div>
    </section>

    <details v-if="contextInputKeys.length" class="llm-section" data-testid="llm-context-section">
      <summary>高级工具绑定</summary>
      <NodeValueFieldsV2
        :model-value="contextInputs"
        :keys="contextInputKeys"
        section="inputs"
        :node-type="nodeType"
        :readonly="readonly"
        :definition="definition"
        :catalog="catalog"
        @update:model-value="mergeInputs"
        @draft-validity="validity('tools', $event)"
        @draft-change="emit('draft-change')"
      />
    </details>

    <details v-if="nodeType === 'react' && showAgentSettings" class="llm-section" data-testid="llm-agent-section">
      <summary>Agent 参数（max_iterations / mcp_servers · JSON）</summary>
      <NodeValueFieldsV2
        :model-value="agentConfig"
        :keys="AGENT_CONFIG_KEYS"
        section="config"
        :node-type="nodeType"
        :readonly="readonly"
        @update:model-value="mergeConfig(AGENT_CONFIG_KEYS, $event)"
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
        <div v-for="field in samplingFields" :key="field.key" :data-testid="`sampling-${field.key}`">
          <BoundValueField :model-value="config[field.key]" :type="field.type" :title="field.label" :test-id="`config-${field.key}`" :field-path="['config', field.key]" :supports-ref="false" :supports-template="false" :readonly="readonly" @update:model-value="configField(field.key, $event)" @clear="clearConfig(field.key)" @draft-validity="validity(field.key, $event)" @draft-change="emit('draft-change')" />
        </div>
        <p data-testid="sampling-priority" class="llm-node-form__hint">未覆盖参数{{ hasProviderRef ? '使用资源默认，再使用 SDK 默认' : '使用 SDK 默认（环境路径没有资源默认）' }}；显式 0 会保留。</p>
      </div>
    </details>

    <section class="llm-section">
      <h4 class="llm-section__title">失败时重试</h4>
      <div class="llm-section__grid" :class="{ 'is-readonly': readonly }">
        <BoundValueField v-for="field in retryFields" :key="field.key" :model-value="config[field.key]" :type="field.type" :title="field.label" :test-id="`config-${field.key}`" :field-path="['config', field.key]" :supports-ref="false" :supports-template="false" :readonly="readonly" @update:model-value="configField(field.key, $event)" @clear="clearConfig(field.key)" @draft-validity="validity(field.key, $event)" @draft-change="emit('draft-change')" />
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
        @update:model-value="mergeConfig(ADVANCED_CONFIG_KEYS, $event)"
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
