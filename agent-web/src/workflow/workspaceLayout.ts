interface WorkspaceSize {
  width: number
  height: number
  viewportWidth: number
  rightOpen: boolean
  bottomOpen: boolean
  rightWidth: number
  bottomHeight: number
}
export interface WorkspaceLayout {
  rightWidth: number
  bottomHeight: number
  rightOverlay: boolean
  bottomOverlay: boolean
}
export function workspaceLayout(size: WorkspaceSize): WorkspaceLayout {
  const width = Math.max(0, size.width)
  const height = Math.max(0, size.height)
  const canvasMinimum = size.viewportWidth >= 1440 ? 760 : 600
  const rightMaximum = Math.min(480, width - canvasMinimum)
  const rightOverlay = size.viewportWidth <= 768 || rightMaximum < 320
  const bottomOverlay = height < 480
  return {
    rightOverlay,
    bottomOverlay,
    rightWidth: !size.rightOpen ? 0 : rightOverlay
      ? Math.min(width, Math.max(320, Math.min(480, size.rightWidth)))
      : Math.max(320, Math.min(rightMaximum, size.rightWidth)),
    bottomHeight: !size.bottomOpen ? 0 : Math.min(bottomOverlay ? height : height - 240, Math.max(160, size.bottomHeight)),
  }
}
