import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { compileStyle, parse } from '@vue/compiler-sfc'
import { Window } from 'happy-dom'
import { expect, it } from 'vitest'

const read = (path: string) => readFileSync(fileURLToPath(new URL(path, import.meta.url)), 'utf8')
const vendor = read('../node_modules/element-plus/dist/index.css')
const platform = read('../src/styles/index.css')
const scoped = ['panel/PromptTextarea.vue', 'WorkflowDesignerView.vue', 'WorkflowSecretsDialog.vue'].map(path => {
  const filename = `../src/views/workflow/${path}`
  const { descriptor } = parse(read(filename))
  return descriptor.styles.map(style => compileStyle({ source: style.content, filename, id: 'data-v-consumer', scoped: true }).code).join('\n')
}).join('\n')
function ratio(a: string, b: string): number {
  const lum = (value: string) => {
    const channels = value.startsWith('#') ? value.slice(1).match(/../g)!.map(n => parseInt(n, 16)) : value.match(/[\d.]+/g)!.slice(0, 3).map(Number)
    const c = channels.map(v => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4 })
    return c[0]! * .2126 + c[1]! * .7152 + c[2]! * .0722
  }
  const [l, h] = [lum(a), lum(b)].sort((x, y) => x - y)
  return (h! + .05) / (l! + .05)
}
function page(mode: string) {
  const w = new Window()
  w.document.documentElement.dataset.theme = mode
  const style = w.document.createElement('style')
  style.textContent = `${vendor}\n${platform}\n${scoped}`
  w.document.head.append(style)
  return w
}
for (const mode of ['light', 'dark']) {
  it(`${mode} shared selects use 36px without enlarging canvas selects`, () => {
    const w = page(mode)
    try {
      w.document.body.innerHTML = '<form class="app-form"><div class="el-select"><div class="el-select__wrapper"></div></div></form><div class="el-select"><div class="el-select__wrapper" id="canvas-select"></div></div>'
      expect(w.getComputedStyle(w.document.querySelector('.app-form .el-select__wrapper')!).minHeight).toBe('36px')
      expect(w.getComputedStyle(w.document.getElementById('canvas-select')!).minHeight).toBe('32px')
    } finally { w.happyDOM.abort() }
  })
  it(`${mode} shared form text, help, errors and input states use readable surfaces`, () => {
    const w = page(mode)
    try {
      w.document.body.innerHTML = '<div class="web-agent-form-dialog el-dialog"><form class="app-form"><label class="el-form-item__label">名称</label><p class="app-form-help">辅助说明</p><div class="el-form-item__error">必填</div><div class="el-input"><div class="el-input__wrapper"><input class="el-input__inner" placeholder="输入名称"></div></div><input readonly value="已发布"><input disabled value="锁定"></form></div>'
      const root = w.getComputedStyle(w.document.documentElement)
      const surface = root.getPropertyValue('--color-bg-surface').trim()
      for (const element of w.document.querySelectorAll('label,p,.el-form-item__error')) {
        expect(ratio(w.getComputedStyle(element).color, surface), element.outerHTML).toBeGreaterThanOrEqual(4.5)
      }
      expect(ratio(root.getPropertyValue('--el-text-color-placeholder').trim(), surface)).toBeGreaterThanOrEqual(4.5)
      expect(ratio(root.getPropertyValue('--el-border-color').trim(), surface)).toBeGreaterThanOrEqual(3)
      for (const element of w.document.querySelectorAll('input[readonly],input[disabled]')) {
        const style = w.getComputedStyle(element)
        expect(ratio(style.color, style.backgroundColor)).toBeGreaterThanOrEqual(4.5)
      }
      expect(ratio(root.getPropertyValue('--color-focus-ring').trim(), surface)).toBeGreaterThanOrEqual(3)
    } finally { w.happyDOM.abort() }
  })
  it(`${mode} inline actions retain readable semantic text while solid buttons retain readable ink`, () => {
    const w = page(mode)
    try {
      const surface = w.getComputedStyle(w.document.documentElement).getPropertyValue('--color-bg-surface').trim()
      for (const type of ['primary', 'danger']) for (const variant of ['is-link', 'is-text', 'is-plain', '']) {
        const button = w.document.createElement('button')
        button.className = `el-button el-button--${type} ${variant}`
        w.document.body.append(button)
        const s = w.getComputedStyle(button)
        expect(ratio(s.color, variant ? surface : s.backgroundColor), `${mode} ${type} ${variant}`).toBeGreaterThanOrEqual(4.5)
      }
    } finally { w.happyDOM.abort() }
  })
  it(`${mode} actual scoped native input boundaries remain visible`, () => {
    const w = page(mode)
    try {
      w.document.body.innerHTML = '<div class="prompt-textarea"><textarea data-v-consumer></textarea></div><div class="designer-properties__meta"><input data-v-consumer><select data-v-consumer></select></div><div class="workflow-secrets__form"><input data-v-consumer><select data-v-consumer></select></div>'
      for (const input of w.document.querySelectorAll('input,textarea,select')) {
        const s = w.getComputedStyle(input)
        expect(ratio(s.borderTopColor, s.backgroundColor), input.outerHTML).toBeGreaterThanOrEqual(3)
      }
    } finally { w.happyDOM.abort() }
  })
  it(`${mode} info tags use readable neutral surfaces`, () => {
    const w = page(mode)
    try {
      const tag = w.document.createElement('span')
      tag.className = 'el-tag el-tag--info el-tag--light'
      w.document.body.append(tag)
      const s = w.getComputedStyle(tag)
      expect(ratio(s.color, s.backgroundColor)).toBeGreaterThanOrEqual(4.5)
    } finally { w.happyDOM.abort() }
  })
  it(`${mode} Element Plus focus consumes the formal focus ring`, () => {
    const w = page(mode)
    try {
      const button = w.document.createElement('button')
      button.className = 'el-button el-button--primary'
      w.document.body.append(button)
      expect(w.getComputedStyle(button).getPropertyValue('--el-button-outline-color').trim()).toBe(w.getComputedStyle(w.document.documentElement).getPropertyValue('--color-focus-ring').trim())
    } finally { w.happyDOM.abort() }
  })
}
