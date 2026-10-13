import { computed, ref, shallowRef } from 'vue'
import { listNodeDescriptors } from '@/api/workflow'
import { isNodeDescriptorCollection, type NodeDescriptorCollectionDTO } from '@/workflow/nodeDescriptors'
import { cloneV2Value } from '@/workflow/v2Model'

export { NODE_DESCRIPTORS_CONTEXT, useNodeDescriptorContext } from '@/workflow/nodeDescriptorContext'

/** A designer owns its request generation and immutable successful snapshots. */
export function useNodeDescriptors() {
  const collection = shallowRef<NodeDescriptorCollectionDTO | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  let generation = 0
  const authoritative = computed(() => collection.value !== null && !loading.value && !error.value)
  async function refresh(): Promise<void> {
    const request = ++generation
    loading.value = true
    error.value = null
    try {
      const response = await listNodeDescriptors()
      if (request !== generation) return
      if (!isNodeDescriptorCollection(response)) throw new Error('invalid_node_descriptors')
      collection.value = cloneV2Value(response)
    } catch {
      if (request === generation) error.value = '节点配置加载失败，请重试。现有文档可以继续编辑。'
    } finally {
      if (request === generation) loading.value = false
    }
  }
  async function load(): Promise<void> {
    if (collection.value && !error.value) return
    await refresh()
  }
  return { collection, descriptors: computed(() => collection.value?.node_types ?? []), revision: computed(() => collection.value?.revision ?? null), loading, error, authoritative, load, refresh }
}
