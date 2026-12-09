/* Dragging a native modal dialog by its title area.
   The dialog keeps its centred size; only its top-left inset moves, clamped
   so the title stays reachable. No position is persisted. */

const MIN_VISIBLE = 72
const TITLE_HEIGHT = 48

type DragState = {
  dialog: HTMLDialogElement
  startX: number
  startY: number
  baseLeft: number
  baseTop: number
  moved: boolean
} | null

let drag: DragState = null

function resetPosition(dialog: HTMLDialogElement) {
  dialog.style.marginLeft = ''
  dialog.style.marginTop = ''
  dialog.removeAttribute('data-dialog-moved')
}

function clamp(dialog: HTMLDialogElement, left: number, top: number) {
  const rect = dialog.getBoundingClientRect()
  const width = rect.width || dialog.offsetWidth
  const minLeft = -width + MIN_VISIBLE + 16
  const maxLeft = window.innerWidth - MIN_VISIBLE
  const maxTop = Math.max(0, window.innerHeight - TITLE_HEIGHT)
  return {
    left: Math.min(maxLeft, Math.max(minLeft, left)),
    top: Math.min(maxTop, Math.max(0, top)),
  }
}

function apply(dialog: HTMLDialogElement, left: number, top: number) {
  dialog.style.marginLeft = `${Math.round(left)}px`
  dialog.style.marginTop = `${Math.round(top)}px`
  dialog.setAttribute('data-dialog-moved', 'true')
}

function onMove(event: PointerEvent) {
  if (!drag || String(event.pointerId) !== drag.dialog.dataset.dragPointer) return
  const dialog = drag.dialog
  const next = clamp(dialog, drag.baseLeft + event.clientX - drag.startX, drag.baseTop + event.clientY - drag.startY)
  drag.moved = true
  apply(dialog, next.left, next.top)
}

function onUp(event: PointerEvent) {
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
  if (event.button !== 0 || !event.isPrimary || drag) return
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
    moved: false,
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
      return
    }
    // Freshly opened dialogs return to the centred default.
    resetPosition(dialog)
  }, true)
  window.addEventListener('resize', () => {
    document.querySelectorAll<HTMLDialogElement>('dialog[open][data-dialog-moved]').forEach(dialog => {
      const rect = dialog.getBoundingClientRect()
      const next = clamp(dialog, rect.left, rect.top)
      apply(dialog, next.left, next.top)
    })
  })
}
