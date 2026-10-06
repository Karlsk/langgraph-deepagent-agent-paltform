import type { StreamEvent } from '@/types'

/** Task-local ordering shared by chat and task canvas consumers. */
export function createContiguousTaskCursor(
  taskId: string,
  lastDisplayedSeq: number,
  display: (event: StreamEvent) => void,
) {
  const held = new Map<number, StreamEvent>()
  let contiguous = lastDisplayedSeq

  function accept(event: StreamEvent): void {
    if (event.task_id !== taskId || !Number.isSafeInteger(event.seq) || event.seq! < 0) return
    const seq = event.seq!
    if (seq <= contiguous || held.has(seq)) return
    held.set(seq, event)
    while (held.has(contiguous + 1)) {
      const next = held.get(contiguous + 1)!
      held.delete(contiguous + 1)
      display(next)
      contiguous += 1
    }
  }

  return {
    accept,
    get lastDisplayedSeq(): number { return contiguous },
    get nextCursor(): number { return contiguous + 1 },
    get hasGap(): boolean { return held.size > 0 },
  }
}
