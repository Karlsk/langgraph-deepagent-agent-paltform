import { defineComponent, h } from 'vue'
import { vi } from 'vitest'
import { resourceCardStubs } from './resourceCardStubs'
export const resourceDialogStubs = {
  ...resourceCardStubs,
  ElForm: defineComponent({setup(_, { slots, expose }) { expose({validate:vi.fn().mockResolvedValue(true),clearValidate:vi.fn()}); return()=>h('form',slots.default?.()) }}),
  ElFormItem: defineComponent({setup(_, {slots}){return()=>h('label',slots.default?.())}}),
  ElInput: defineComponent({props:{modelValue:[String,Number],placeholder:String},emits:['update:modelValue'],setup(p,{emit}){return()=>h('textarea',{value:p.modelValue,placeholder:p.placeholder,onInput:(e:Event)=>emit('update:modelValue',(e.target as HTMLTextAreaElement).value)})}}),
  ElButton: defineComponent({props:{loading:Boolean},emits:['click'],setup(p,{slots,emit}){return()=>h('button',{'data-loading':String(p.loading),onClick:()=>emit('click')},slots.default?.())}}),
  ElEmpty: defineComponent({props:{description:String},setup(p){return()=>h('p',p.description)}}),
}
