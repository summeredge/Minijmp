import type { Block } from './bridge'

// Presentation only. Never remove/reorder blocks: table actions use the original index.
const heading = (s: string) => s.trim().replace(/^[-=─—]+\s*|\s*[-=─—]+$/g, '').trim()
export function presentation(blocks: Block[], title: string) {
  const top = heading(title)
  let firstContent = true
  return blocks.map((block, i) => {
    if (block.kind === 'table') {
      const hideCaption = firstContent && !!top && heading(block.title) === top
      firstContent = false
      return { text: '', hideCaption }
    }
    const lines = block.text.trim().split(/\r?\n/)
    if (firstContent && top && heading(lines[0] ?? '') === top) lines.shift()
    // Some results print their upcoming table's caption as the last line of a text block.
    const next = blocks[i + 1]
    if (next?.kind === 'table' && next.title.trim() && heading(lines.at(-1) ?? '') === heading(next.title)) lines.pop()
    const text = lines.join('\n').trim().replace(
      'p 值保留三位小数，0.000 为舍入显示。',
      'p 值通常保留三位小数；检验结果表首屏可能舍入为 0 的非零值使用科学计数法。')
    if (text) firstContent = false
    return { text, hideCaption: false }
  })
}
