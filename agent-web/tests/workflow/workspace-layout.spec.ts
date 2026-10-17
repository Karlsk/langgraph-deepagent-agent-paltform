import { expect, it } from 'vitest'
import { workspaceLayout } from '@/workflow/workspaceLayout'
const base = { width: 1240, height: 720, viewportWidth: 1440, rightOpen: true, bottomOpen: false, rightWidth: 380, bottomHeight: 240 }
it('reserves the default border-box dock and keeps the desktop canvas minimum', () => {
  const layout = workspaceLayout(base)
  expect(layout).toMatchObject({ rightWidth: 380, bottomHeight: 0, rightOverlay: false, bottomOverlay: false })
  expect(base.width - layout.rightWidth).toBeGreaterThanOrEqual(760)
  expect(workspaceLayout({ ...base, width: 1080, viewportWidth: 1280 }).rightWidth).toBe(380)
})
it.each([[10, 320], [900, 480], [380, 380]])('clamps requested right width %i to %i', (rightWidth, expected) => {
  expect(workspaceLayout({ ...base, rightWidth }).rightWidth).toBe(expected)
})
it('caps resize at the actual remaining space and overlays when it cannot fit 320px', () => {
  expect(workspaceLayout({ ...base, width: 1120, rightWidth: 480 }).rightWidth).toBe(360)
  expect(workspaceLayout({ ...base, width: 1079 })).toMatchObject({ rightOverlay: true, rightWidth: 380 })
})
it('uses a closable overlay at 768px and fits even smaller parent regions', () => {
  expect(workspaceLayout({ ...base, width: 768, viewportWidth: 768 }).rightOverlay).toBe(true)
  expect(workspaceLayout({ ...base, width: 280, viewportWidth: 768 }).rightWidth).toBe(280)
})
it('does not reserve hidden panels and retains at least 240px above the bottom dock', () => {
  expect(workspaceLayout({ ...base, rightOpen: false }).rightWidth).toBe(0)
  expect(workspaceLayout({ ...base, bottomOpen: true, bottomHeight: 900 })).toMatchObject({ bottomHeight: 480, bottomOverlay: false })
  expect(workspaceLayout({ ...base, height: 479, bottomOpen: true })).toMatchObject({ bottomHeight: 240, bottomOverlay: true })
  expect(workspaceLayout({ ...base, height: 180, bottomOpen: true }).bottomHeight).toBe(180)
})
