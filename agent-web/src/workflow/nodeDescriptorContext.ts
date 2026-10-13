import { inject, shallowRef, type InjectionKey, type ShallowRef } from 'vue'
import type { NodeDescriptorCollectionDTO } from './nodeDescriptors'
export const NODE_DESCRIPTORS_CONTEXT: InjectionKey<Readonly<ShallowRef<NodeDescriptorCollectionDTO | null>>> = Symbol('node_descriptors')
export function useNodeDescriptorContext() { return inject(NODE_DESCRIPTORS_CONTEXT, shallowRef<NodeDescriptorCollectionDTO | null>(null)) }
