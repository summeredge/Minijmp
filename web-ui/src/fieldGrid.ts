/* Align ordinary fields within a form. Wrap labels that need extra lines
   and stack a field only when its side-by-side control no longer fits. */

import { nextTick } from 'vue'

const MIN_LABEL = 96
const MAX_LABEL = 260
const MIN_CONTROL = 96
const FALLBACK_ATTRS = ['data-field-wrap', 'data-field-stack'] as const

function clearFallbacks(dialog: Element) {
  for (const label of dialog.querySelectorAll('label[data-field-wrap], label[data-field-stack]')) {
    for (const attribute of FALLBACK_ATTRS) label.removeAttribute(attribute)
  }
}

function labelTextWidth(label: Element): number {
  const first = label.firstChild
  if (!first) return 0
  const range = document.createRange()
  if (first.nodeType === Node.TEXT_NODE) range.selectNodeContents(first)
  else range.selectNode(first as Element)
  return range.getBoundingClientRect().width
}

export function fitFieldLabels(dialog: Element): number {
  clearFallbacks(dialog)
  const labels = [...dialog.querySelectorAll('label')]
    .filter(label => !label.closest(
      '.query-condition, .pi-config-row, .pi-search-row, .pi-connection, .pi-times, .pi-tag, .plot-axis-grid'))
    .filter(label => {
      const style = getComputedStyle(label)
      // Stacked axis fields and flex checkbox rows do not own a label column.
      return style.display === 'grid' && style.gridTemplateColumns.split(/\s+/).filter(Boolean).length > 1
    })
  const widths = labels.map(labelTextWidth)
  if (!widths.length) return 0
  const width = Math.min(MAX_LABEL, Math.max(MIN_LABEL, Math.ceil(Math.max(...widths)) + 10))
  ;(dialog as HTMLElement).style.setProperty('--ui-field-label', `${width}px`)
  dialog.setAttribute('data-field-label', String(width))
  const fallback = labels.map((label, index) => {
    const style = getComputedStyle(label)
    const [labelTrack, controlTrack] = style.gridTemplateColumns.split(/\s+/).map(value => parseFloat(value))
    // Exclude special multi-element labels not backed by a regular field.
    if (!label.querySelector(':scope > :is(input, select, textarea, .field-inline)')) return null
    return {
      label, wrap: widths[index] > labelTrack, stack: controlTrack < MIN_CONTROL,
    }
  })
  for (const field of fallback) {
    if (!field) continue
    if (field.wrap) field.label.setAttribute('data-field-wrap', '')
    if (field.stack) field.label.setAttribute('data-field-stack', '')
  }
  return width
}

type Controller = {
  observer: MutationObserver
  resize: ResizeObserver
  frame: number
}

const controllers = new WeakMap<Element, Controller>()

function schedule(controller: Controller, dialog: Element) {
  cancelAnimationFrame(controller.frame)
  // Vue has already flushed its DOM update when watchFieldLabels is called;
  // this frame waits for the browser to lay the new fields out.
  controller.frame = requestAnimationFrame(() => fitFieldLabels(dialog))
}

export function watchFieldLabels(dialog: Element): void {
  let controller = controllers.get(dialog)
  if (!controller) {
    const observer = new MutationObserver(records => {
      // Writing --ui-field-label on the dialog must not feed the observer.
      const changed = records.some(record => record.type === 'childList'
        || record.target !== dialog || !['style', 'open', 'data-field-label'].includes(record.attributeName ?? ''))
      if (changed) schedule(controller!, dialog)
    })
    const resize = new ResizeObserver(() => schedule(controller!, dialog))
    controller = { observer, resize, frame: 0 }
    controllers.set(dialog, controller)
    dialog.addEventListener('close', () => {
      observer.disconnect()
      resize.disconnect()
      clearFallbacks(dialog)
      cancelAnimationFrame(controller!.frame)
      controller!.frame = 0
      // A reopened dialog must publish a fresh measurement; the previous
      // width belongs to the old field set and cannot be reused.
      dialog.removeAttribute('data-field-label')
      ;(dialog as HTMLElement).style.removeProperty('--ui-field-label')
    })
  }
  fitFieldLabels(dialog)
  controller.observer.observe(dialog, { childList: true, characterData: true, subtree: true, attributes: true,
    attributeFilter: ['hidden', 'style', 'class', 'disabled', 'open'] })
  controller.resize.observe(dialog)
  schedule(controller, dialog)
}

let installed = false

/* One capture-phase listener covers every dialog, including dialogs owned by
   child components. `toggle` does not bubble, but capture reaches it. */
export function installFieldMatrices(): void {
  if (installed) return
  installed = true
  document.addEventListener('toggle', event => {
    const dialog = event.target
    if (!(dialog instanceof HTMLDialogElement) || !dialog.open) return
    // Model and field changes made in the same tick as showModal() must render
    // before the label width is measured.
    void nextTick(() => watchFieldLabels(dialog))
  }, true)
}
