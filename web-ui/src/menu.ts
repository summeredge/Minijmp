// Small, monochrome symbols keep the graph menu scannable without changing its accessible names.
export const menuIconPaths = {
  plot: 'M2 2v12h12 M4 10l3-4 3 2 4-5',
  layout: 'M2 2h12v12H2z M8 2v12 M2 8h12',
  distribution: 'M2 13h12 M3 12V9h3v3 M6 12V4h3v8 M9 12V7h3v5',
  category: 'M2 13h12 M3 11V7h2v4z M7 11V3h2v8z M11 11V5h2v6z',
  relation: 'M2 2v12h12 M5 10h1v1H5z M8 6h1v1H8z M11 8h1v1h-1z M12 3h1v1h-1z',
  trend: 'M2 2v12h12 M4 10l3-4 2 2 4-5',
  probability: 'M2 2v12h12 M4 12l9-9 M4 9h1 M8 6h1 M11 4h1',
  surface: 'M2 10l5-7 7 4-5 6z M4 7l7 4 M5 12l6-7',
  clear: 'M3 4h10 M6 4V2h4v2 M4 5l1 9h6l1-9 M7 7v4 M9 7v4',
  report: 'M3 2h7l3 3v9H3z M10 2v4h3 M5 9h6 M5 11h4',
} as const

export type MenuIcon = keyof typeof menuIconPaths

export type MenuNode = {
  label?: string
  icon?: MenuIcon
  action?: () => void
  disabled?: boolean
  shortcut?: string
  children?: MenuNode[]
  separator?: boolean
  hidden?: boolean
}

export type MenuDefinition = {
  label: string
  items: MenuNode[]
  scrollable?: boolean
}

export function graphSection(icon: MenuIcon, items: MenuNode[]): MenuNode[] {
  return [{ separator: true }, ...items.map(item => ({ ...item, icon: item.icon ?? icon }))]
}
