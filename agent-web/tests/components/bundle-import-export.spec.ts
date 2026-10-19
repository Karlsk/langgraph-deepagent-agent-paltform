// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { defineComponent } from 'vue'
import { enableAutoUnmount, flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import Bundle from '@/views/bundle/BundleImportExport.vue'
const api = vi.hoisted(() => ({ getBundleCatalog: vi.fn(), exportBundle: vi.fn(), previewBundleImport: vi.fn(), importBundle: vi.fn() }))
vi.mock('@/api/bundle', () => api)
vi.mock('@/utils/notify', () => ({ notifySuccess: vi.fn() }))
const Button = defineComponent({ name: 'ElButton', props: ['disabled', 'loading'], emits: ['click'], template: '<button :disabled="disabled || loading" @click="$emit(\'click\')"><slot /></button>' })
const Checkbox = defineComponent({ name: 'ElCheckbox', props: ['modelValue', 'value', 'disabled'], emits: ['update:modelValue', 'change'], template: '<label><input type="checkbox" :disabled="disabled" :checked="!!modelValue" @change="$emit(\'update:modelValue\',!modelValue);$emit(\'change\',!modelValue)" /><slot /></label>' })
const Group = defineComponent({ name: 'ElCheckboxGroup', props: ['modelValue'], emits: ['update:modelValue', 'change'], template: '<section><slot /></section>' })
const Upload = defineComponent({ name: 'ElUpload', props: ['onChange'], template: '<section><slot /><slot name="tip" /></section>' })
const box = { template: '<div><slot /><slot name="title" /></div>' }
const empty = () => ({ providers: [], skills: [], subagents: [], apps: [], mcps: [] })
const payload = { version: '1.0', exported_at: '2026-10-19T00:00:00Z', providers: [{ name: 'new' }], skills: [], subagents: [], apps: [], mcps: [] }
const createUrl = vi.fn(() => 'blob:synthetic'), revoke = vi.fn()
const originalCreate = Object.getOwnPropertyDescriptor(URL, 'createObjectURL'), originalRevoke = Object.getOwnPropertyDescriptor(URL, 'revokeObjectURL')
enableAutoUnmount(afterEach)
beforeEach(() => {
 vi.clearAllMocks()
 api.getBundleCatalog.mockResolvedValue({ ...empty(), providers: [{ name: 'p1' }, { name: 'p2' }], skills: [{ name: 'skill' }] })
 api.exportBundle.mockResolvedValue(new Blob(['{}']))
 api.previewBundleImport.mockResolvedValue({ ...empty(), providers: [{ name: 'new', action: 'create' }, { name: 'old', action: 'skip', reason: 'exists' }] })
 api.importBundle.mockResolvedValue({ ...empty(), providers: [{ name: 'new', status: 'created' }, { name: 'old', status: 'skipped' }, { name: 'bad', status: 'error', message: 'synthetic failure' }] })
 Object.defineProperty(URL, 'createObjectURL', { configurable: true, value: createUrl })
 Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: revoke })
 vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
})
afterEach(() => {
 vi.restoreAllMocks()
 if (originalCreate) Object.defineProperty(URL, 'createObjectURL', originalCreate); else Reflect.deleteProperty(URL, 'createObjectURL')
 if (originalRevoke) Object.defineProperty(URL, 'revokeObjectURL', originalRevoke); else Reflect.deleteProperty(URL, 'revokeObjectURL')
})
async function render() { const w = mount(Bundle, { global: { stubs: { ElButton: Button, ElCheckbox: Checkbox, ElCheckboxGroup: Group, ElUpload: Upload, ElTabs: box, ElTabPane: box, ElIcon: box, ElTag: box, ElAlert: box } } }); await flushPromises(); return w }
function button(w: VueWrapper, text: string) { const result = w.findAll('button').find(b => b.text().replace(/\s+/g, '').startsWith(text)); expect(result).toBeDefined(); return result! }
async function upload(w: VueWrapper, name = 'fixture.json') { const file = new File([JSON.stringify(payload)], name, { type: 'application/json' }); w.getComponent(Upload).props('onChange')({ raw: file }); await flushPromises(); return file }
async function preview(w: VueWrapper) { await upload(w); await button(w, '解析预览').trigger('click'); await flushPromises() }
it('preserves partial and full export selection and releases each download URL', async () => {
 const w = await render(); expect(button(w, '导出').attributes('disabled')).toBeDefined()
 const group = w.findAllComponents(Group)[0]!
 group.vm.$emit('update:modelValue', ['p1']); group.vm.$emit('change'); await flushPromises()
 await button(w, '导出').trigger('click'); await flushPromises()
 expect(api.exportBundle).toHaveBeenLastCalledWith({ providers: ['p1'] })
 group.vm.$emit('update:modelValue', ['p1', 'p2']); group.vm.$emit('change'); await flushPromises()
 await button(w, '导出').trigger('click'); await flushPromises()
 expect(api.exportBundle).toHaveBeenLastCalledWith({ providers: '*' })
 expect(revoke).toHaveBeenCalledTimes(2); expect(revoke).toHaveBeenLastCalledWith('blob:synthetic')
})
it('previews the selected file and imports only selected create entries with the unchanged bundle', async () => {
 const w = await render(); const file = await upload(w)
 expect(w.findAll('button').some(b => b.text() === '执行导入')).toBe(false)
 await button(w, '解析预览').trigger('click'); await flushPromises()
 expect(api.previewBundleImport).toHaveBeenCalledWith(file)
 const skipped = w.findAllComponents(Checkbox).find(c => c.props('value') === 'old')!
 expect(skipped.props('disabled')).toBe(true)
 const imported = w.findAllComponents(Group).at(-1)!
 expect(imported.props('modelValue')).toEqual(['new'])
 await button(w, '执行导入').trigger('click'); await flushPromises()
 expect(api.importBundle).toHaveBeenCalledWith(payload, { providers: ['new'] })
 expect(w.text()).toContain('已创建'); expect(w.text()).toContain('已跳过'); expect(w.text()).toContain('synthetic failure')
 await button(w, '继续导入').trigger('click'); await flushPromises(); expect(w.findComponent(Upload).exists()).toBe(true)
})
it('keeps export selection separate from import reset and preserves select-all toggling', async () => {
 const w = await render(); const all = w.findAllComponents(Checkbox)[0]!
 await all.get('input').setValue(true)
 expect(button(w, '导出').text()).toContain('2')
 await preview(w); await button(w, '重新选择').trigger('click'); await flushPromises()
 expect(w.findComponent(Upload).exists()).toBe(true); expect(button(w, '导出').text()).toContain('2')
 await all.get('input').setValue(false); expect(button(w, '导出').attributes('disabled')).toBeDefined()
})
it('provides an accessible page heading and retries a failed catalog read', async () => {
 api.getBundleCatalog.mockRejectedValueOnce(new Error('503'))
 const w = await render()
 expect(w.get('h1').text()).toContain('配置迁移')
 expect(w.find('[data-testid="bundle-catalog-error"]').exists()).toBe(true)
 await w.get('[data-testid="bundle-catalog-retry"]').trigger('click'); await flushPromises()
 expect(w.find('[data-testid="bundle-catalog-error"]').exists()).toBe(false)
 expect(w.text()).toContain('p1')
})
it('does not install a late preview after a different file was selected', async () => {
 const w = await render(); let finish!: (value: unknown) => void
 api.previewBundleImport.mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
 await upload(w, 'A.json'); await button(w, '解析预览').trigger('click')
 await button(w, '重新选择').trigger('click'); await upload(w, 'B.json')
 finish({ ...empty(), providers: [{ name: 'old-file-only', action: 'create' }] }); await flushPromises()
 expect(w.text()).toContain('B.json'); expect(w.text()).not.toContain('old-file-only')
 expect(button(w, '解析预览').attributes('disabled')).toBeUndefined()
})
it('prevents repeated import while the selected file is being read', async () => {
 const w = await render(); const file = await upload(w)
 await button(w, '解析预览').trigger('click'); await flushPromises()
 let finish!: (value: string) => void
 vi.spyOn(file, 'text').mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
 await button(w, '执行导入').trigger('click'); await button(w, '执行导入').trigger('click'); await flushPromises()
 expect(api.importBundle).not.toHaveBeenCalled()
 finish(JSON.stringify(payload)); await flushPromises()
 expect(api.importBundle).toHaveBeenCalledTimes(1)
})
it('keeps a new file intact when a previous explicit import finishes', async () => {
 const w = await render(); await preview(w); let finish!: (value: unknown) => void
 api.importBundle.mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
 await button(w, '执行导入').trigger('click'); await flushPromises()
 await button(w, '重新选择').trigger('click'); await upload(w, 'next.json')
 finish({ ...empty(), providers: [{ name: 'previous-only', status: 'created' }] }); await flushPromises()
 expect(w.text()).toContain('next.json'); expect(w.text()).not.toContain('previous-only')
})
it('shows a file read failure without importing and permits a deliberate retry', async () => {
 const w = await render(); const file = await upload(w)
 await button(w, '解析预览').trigger('click'); await flushPromises()
 vi.spyOn(file, 'text').mockRejectedValueOnce(new Error('not readable'))
 await button(w, '执行导入').trigger('click'); await flushPromises()
 expect(api.importBundle).not.toHaveBeenCalled()
 expect(w.find('[data-testid="bundle-import-error"]').exists()).toBe(true)
 await button(w, '执行导入').trigger('click'); await flushPromises()
 expect(api.importBundle).toHaveBeenCalledTimes(1)
})
