/* Field Matrix: one label column per form, wide enough for every label in it.
   Widths are measured from real rendered text so no label wraps or clips while
   all controls in the form still share the same grid edge. */

const MIN_LABEL = 96
const MAX_LABEL = 260

function labelTextWidth(label: Element): number {
  const first = label.firstChild
  if (!first) return 0
  const range = document.createRange()
  if (first.nodeType === Node.TEXT_NODE) range.selectNodeContents(first)
  else range.selectNode(first as Element)
  return range.getBoundingClientRect().width
}

export function fitFieldLabels(dialog: Element): number {
  const labels = [...dialog.querySelectorAll('label')]
  const widths = labels
    .filter(label => getComputedStyle(label).display === 'grid')
    .map(labelTextWidth)
  if (!widths.length) return 0
  const width = Math.min(MAX_LABEL, Math.max(MIN_LABEL, Math.ceil(Math.max(...widths)) + 10))
  ;(dialog as HTMLElement).style.setProperty('--ui-field-label', `${width}px`)
  dialog.setAttribute('data-field-label', String(width))
  return width
}

const observed = new WeakSet<Element>()

export function watchFieldLabels(dialog: Element): void {
  fitFieldLabels(dialog)
  if (observed.has(dialog)) return
  observed.add(dialog)
  let frame = 0
  const observer = new MutationObserver(() => {
    cancelAnimationFrame(frame)
    frame = requestAnimationFrame(() => fitFieldLabels(dialog))
  })
  observer.observe(dialog, { childList: true, subtree: true, attributes: true,
    attributeFilter: ['hidden', 'style', 'class', 'disabled'] })
  dialog.addEventListener('close', () => { observer.disconnect(); frame = 0 })
}
