export type MenuNode = {
  label?: string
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
}
