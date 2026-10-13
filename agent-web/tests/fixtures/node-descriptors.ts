import fixture from './node-descriptors.json'
import { createNodeDefaults, type NodeDescriptorCollectionDTO } from '@/workflow/nodeDescriptors'
export const descriptors = fixture as unknown as NodeDescriptorCollectionDTO
export const DEFAULT_CONFIGS = Object.fromEntries(descriptors.node_types.map(item => [item.type, createNodeDefaults(item.type, item).config]))
export const DEFAULT_INPUTS = Object.fromEntries(descriptors.node_types.map(item => [item.type, createNodeDefaults(item.type, item).inputs]))
export const DEFAULT_OUTPUTS = Object.fromEntries(descriptors.node_types.map(item => [item.type, item.default_outputs]))
