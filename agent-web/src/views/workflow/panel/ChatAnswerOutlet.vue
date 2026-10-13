<script setup lang="ts">
import { computed } from 'vue'
import { useConfirm } from '@/composables/useConfirm'
import { chatAnswerProviders, chatStreamingBlockers } from '@/workflow/v2Outputs'
import type { WorkflowDefinitionV2DTO } from '@/workflow/v2Model'

const props = withDefaults(defineProps<{ definition: WorkflowDefinitionV2DTO; readonly?: boolean }>(), { readonly: false })
const emit = defineEmits<{ patch: [value: { outputs: WorkflowDefinitionV2DTO['outputs'] }] }>()

const providers = computed(() => chatAnswerProviders(props.definition))
const blockers = computed(() => chatStreamingBlockers(props.definition))
/** chat 声明了 outputs 就会关闭 token 流式（answer_stream.py:24-27）。 */
const legacy = computed(() => props.definition.outputs)
const useStreaming = useConfirm(
  '确认移除已声明的输出字段？chat 的回答改由 is_answer 节点流式提供，移除后才能恢复 token 流式。',
  async () => { emit('patch', { outputs: [] }) },
  { successMessage: '已改为流式输出' },
)
</script>

<template>
  <div class="chat-outlet" data-testid="chat-answer-outlet">
    <p class="chat-outlet__fixed">
      <code>answer</code> · <code>str</code> · 流式
      <span class="chat-outlet__note">chat 的输出是固定的对话文本，不声明 definition.outputs。</span>
    </p>
    <p data-testid="chat-answer-providers">
      提供方：
      <template v-if="providers.length">{{ providers.map(node => `${node.name || node.key}（${node.type}）`).join('、') }}</template>
      <template v-else>无</template>
    </p>
    <p v-if="!providers.length" class="chat-outlet__missing" role="alert" data-testid="chat-answer-missing">
      ANSWER_OUTLET_MISSING：chat 需要一个回答来源；请在某个 llm/react 节点的配置里勾选 Answer（is_answer）。
    </p>
    <p data-testid="chat-streaming">
      流式：{{ blockers.length ? '不可证' : '可证' }}
      <span v-if="blockers.length" class="chat-outlet__note">{{ blockers.join('；') }}</span>
      <span class="chat-outlet__note">提示，不是判定：后端 answer_stream_source 还会做可达性证明。</span>
    </p>
    <section v-if="legacy.length" class="chat-outlet__legacy" data-testid="chat-answer-legacy">
      <p class="chat-outlet__warning" role="alert">
        已声明 {{ legacy.length }} 个输出字段（{{ legacy.map(field => `${field.key}:${field.type}`).join('、') }}），
        token 流式已关闭（answer_stream.py:26）。
      </p>
      <ul>
        <li v-for="field in legacy" :key="field.key">
          <code>{{ field.key }}</code> · {{ field.type }}
          <span v-if="field.required"> · 必填</span>
          <span v-if="field.description"> · {{ field.description }}</span>
        </li>
      </ul>
      <button
        v-if="!readonly"
        type="button"
        class="app-btn app-btn--secondary"
        data-testid="chat-use-streaming"
        @click="useStreaming"
      >改为流式（移除 answer 声明）</button>
    </section>
  </div>
</template>

<style scoped>
.chat-outlet { display: flex; flex-direction: column; gap: 8px; }
.chat-outlet p { margin: 0; font-size: 13px; }
.chat-outlet ul { margin: 0; padding-left: 18px; font-size: 12px; color: var(--color-text-secondary); }
.chat-outlet__fixed { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.chat-outlet__note { font-size: 12px; color: var(--color-text-tertiary); }
.chat-outlet__missing { color: var(--color-danger-600); }
.chat-outlet__warning { color: var(--color-warning-600); }
.chat-outlet__legacy { display: flex; flex-direction: column; gap: 6px; }
</style>
