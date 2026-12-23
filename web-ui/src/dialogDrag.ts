/* Dragging a native modal dialog by its title area.
   The dialog keeps its centred size; only its top-left inset moves, clamped
   so the title stays reachable. No position is persisted. */

const TITLE_HEIGHT = 48

type DragState = {
  dialog: HTMLDialogElement
  startX: number
  startY: number
  baseLeft: number
  baseTop: number
} | null

type ResizeState = {
  dialog: HTMLDialogElement
  startX: number
  startY: number
  startW: number
  startH: number
  minW: number
  minH: number
  maxW: number
  maxH: number
} | null

let drag: DragState = null
let resizing: ResizeState = null
let resizeObservation: ResizeObserver | undefined

function resetPosition(dialog: HTMLDialogElement) {
  resizeObservation?.unobserve(dialog)
  dialog.style.removeProperty('--dialog-drag-left')
  dialog.style.removeProperty('--dialog-drag-top')
  dialog.removeAttribute('data-dialog-moved')
  if (dialog.dataset.resized) {
    dialog.style.removeProperty('width')
    dialog.style.removeProperty('height')
    delete dialog.dataset.resized
  }
}

function clamp(dialog: HTMLDialogElement, left: number, top: number) {
  const rect = dialog.getBoundingClientRect()
  const maxLeft = Math.max(0, window.innerWidth - rect.width)
  const maxTop = Math.max(0, window.innerHeight - rect.height)
  return {
    left: Math.min(maxLeft, Math.max(0, left)),
    top: Math.min(maxTop, Math.max(0, top)),
  }
}

function apply(dialog: HTMLDialogElement, left: number, top: number) {
  dialog.style.setProperty('--dialog-drag-left', `${left}px`)
  dialog.style.setProperty('--dialog-drag-top', `${top}px`)
  if (!dialog.hasAttribute('data-dialog-moved')) resizeObservation?.observe(dialog)
  dialog.setAttribute('data-dialog-moved', 'true')
}

function onMove(event: PointerEvent) {
  if (resizing && String(event.pointerId) === resizing.dialog.dataset.resizePointer) {
    const nextW = Math.min(resizing.maxW, Math.max(resizing.minW, resizing.startW + event.clientX - resizing.startX))
    const nextH = Math.min(resizing.maxH, Math.max(resizing.minH, resizing.startH + event.clientY - resizing.startY))
    resizing.dialog.style.width = `${nextW}px`
    resizing.dialog.style.height = `${nextH}px`
    event.preventDefault()
    return
  }
  if (!drag || String(event.pointerId) !== drag.dialog.dataset.dragPointer) return
  const dialog = drag.dialog
  const next = clamp(dialog, drag.baseLeft + event.clientX - drag.startX, drag.baseTop + event.clientY - drag.startY)
  apply(dialog, next.left, next.top)
}

function onUp(event: PointerEvent) {
  if (resizing && String(event.pointerId) === resizing.dialog.dataset.resizePointer) {
    const dialog = resizing.dialog
    try { dialog.releasePointerCapture(event.pointerId) } catch { /* already released */ }
    resizing = null
    delete dialog.dataset.resizePointer
    return
  }
  if (!drag || String(event.pointerId) !== drag.dialog.dataset.dragPointer) return
  const dialog = drag.dialog
  try { dialog.releasePointerCapture(event.pointerId) } catch { /* already released */ }
  drag = null
  dialog.removeAttribute('data-dragging')
  delete dialog.dataset.dragPointer
}

function isInteractive(target: EventTarget | null): boolean {
  return target instanceof HTMLElement && Boolean(target.closest('button, input, select, textarea, a, label, summary, [role="button"], [tabindex]'))
}

function onDown(event: PointerEvent) {
  if (event.button !== 0 || !event.isPrimary || drag || resizing) return
  const handle = event.target instanceof HTMLElement ? event.target.closest('.dialog-resize') : null
  if (handle) {
    const dialog = handle.closest('dialog')
    if (!dialog || !dialog.open) return
    const rect = dialog.getBoundingClientRect()
    dialog.dataset.resized = 'true'
    dialog.dataset.resizePointer = String(event.pointerId)
    dialog.style.width = `${rect.width}px`
    dialog.style.height = `${rect.height}px`
    apply(dialog, rect.left, rect.top)
    resizing = {
      dialog,
      startX: event.clientX,
      startY: event.clientY,
      startW: rect.width,
      startH: rect.height,
      minW: Math.min(560, window.innerWidth * 0.94),
      minH: 320,
      maxW: Math.max(rect.width, Math.min(window.innerWidth * 0.96, window.innerWidth - rect.left)),
      maxH: Math.max(rect.height, Math.min(window.innerHeight * 0.94, window.innerHeight - rect.top)),
    }
    try { dialog.setPointerCapture(event.pointerId) } catch { /* capture is best-effort */ }
    event.preventDefault()
    event.stopPropagation()
    return
  }
  const dialog = event.target instanceof HTMLElement ? event.target.closest('dialog') : null
  if (!dialog || !dialog.open || isInteractive(event.target)) return
  const title = dialog.querySelector('h2, .dialog-head, .dialog-title, legend')
  const inTitle = title instanceof HTMLElement && (targetWithin(event, title) || (event.target === dialog))
  // Native dialogs are centred with auto margins; their own padding area is
  // the drag handle when there is no explicit heading element.
  const rect = dialog.getBoundingClientRect()
  const nearTop = event.clientY - rect.top <= TITLE_HEIGHT
  if (!inTitle && !nearTop) return
  const current = rect
  drag = {
    dialog,
    startX: event.clientX,
    startY: event.clientY,
    baseLeft: current.left,
    baseTop: current.top,
  }
  dialog.dataset.dragPointer = String(event.pointerId)
  dialog.setAttribute('data-dragging', 'true')
  try { dialog.setPointerCapture(event.pointerId) } catch { /* capture is best-effort */ }
  event.preventDefault()
}

function targetWithin(event: PointerEvent, title: HTMLElement): boolean {
  const rect = title.getBoundingClientRect()
  return event.clientX >= rect.left && event.clientX <= rect.right && event.clientY >= rect.top && event.clientY <= rect.bottom
}

let installed = false

export function installDialogDrag(): void {
  if (installed || typeof document === 'undefined') return
  installed = true
  function keepVisible(dialog: HTMLDialogElement) {
    const rect = dialog.getBoundingClientRect()
    const next = clamp(dialog, rect.left, rect.top)
    if (next.left !== rect.left || next.top !== rect.top) apply(dialog, next.left, next.top)
  }
  resizeObservation = new ResizeObserver(entries => {
    for (const entry of entries)
      if (entry.target instanceof HTMLDialogElement && entry.target.open) keepVisible(entry.target)
  })
  document.addEventListener('pointerdown', onDown, true)
  document.addEventListener('pointermove', onMove, true)
  document.addEventListener('pointerup', onUp, true)
  document.addEventListener('pointercancel', onUp, true)
  document.addEventListener('toggle', event => {
    const dialog = event.target
    if (!(dialog instanceof HTMLDialogElement)) return
    if (!dialog.open) {
      resetPosition(dialog)
      if (drag?.dialog === dialog) drag = null
      if (resizing?.dialog === dialog) resizing = null
      return
    }
    // Freshly opened dialogs return to the centred default.
    resetPosition(dialog)
  }, true)
  window.addEventListener('resize', () => {
    document.querySelectorAll<HTMLDialogElement>('dialog[open][data-dialog-moved]').forEach(keepVisible)
  })
}
