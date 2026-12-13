<script setup lang="ts">
import { computed, nextTick } from 'vue'
import { menuIconPaths, type MenuNode } from './menu'

const props = defineProps<{
  items: MenuNode[]
  prefix: number[]
  active: number[]
  setActive: (path: number[]) => void
  activate: (item: MenuNode) => void
}>()

const visible = computed(() => props.items
  .map((item, index) => ({ item, index }))
  .filter(entry => !entry.item.hidden))
const openIndex = computed(() => {
  if (props.active.length <= props.prefix.length) return -1
  if (!props.prefix.every((value, index) => props.active[index] === value)) return -1
  return props.active[props.prefix.length]
})

function isOpen(index: number) {
  return openIndex.value === index
}


function hover(index: number) {
  const item = props.items[index]
  if (item.children?.length) props.setActive([...props.prefix, index])
  else if (props.active.length > props.prefix.length) props.setActive([...props.prefix])
}

function select(index: number) {
  const item = props.items[index]
  if (item.disabled) return
  if (item.children?.length) {
    props.setActive([...props.prefix, index])
    return
  }
  props.activate(item)
}

function menuButtons(element: HTMLElement): HTMLElement[] {
  const panel = element.closest('[role="menu"]')
  if (!panel) return []
  return [...panel.querySelectorAll<HTMLElement>(':scope > .menu-row > .menu-command')]
    .filter(button => !(button as HTMLButtonElement).disabled)
}

function itemKey(event: KeyboardEvent, index: number) {
  const button = event.currentTarget as HTMLElement
  const buttons = menuButtons(button)
  const current = buttons.indexOf(button)
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    if (!buttons.length) return
    event.preventDefault()
    const next = Math.max(0, Math.min(buttons.length - 1,
      current + (event.key === 'ArrowDown' ? 1 : -1)))
    if (openIndex.value >= 0) props.setActive([...props.prefix])
    buttons[next].focus()
    return
  }
  if (event.key === 'Home' || event.key === 'End') {
    if (!buttons.length) return
    event.preventDefault()
    if (openIndex.value >= 0) props.setActive([...props.prefix])
    buttons[event.key === 'Home' ? 0 : buttons.length - 1].focus()
    return
  }
  if (event.key === 'ArrowRight') {
    const item = props.items[index]
    if (!item.children?.length) return
    event.preventDefault()
    props.setActive([...props.prefix, index])
    void nextTick(() => {
      button.parentElement?.querySelector<HTMLElement>(':scope > .submenu > .menu-row > .menu-command:not(:disabled)')?.focus()
    })
    return
  }
  if (event.key === 'ArrowLeft') {
    if (props.prefix.length <= 1) return
    event.preventDefault()
    const parentRow = button.closest('.menu-row')?.parentElement?.closest('.menu-row')
    props.setActive(props.prefix.slice(0, -1))
    void nextTick(() => parentRow?.querySelector<HTMLElement>(':scope > .menu-command')?.focus())
  }
}


</script>

<template>
  <template v-for="entry in visible" :key="entry.index">
    <div v-if="entry.item.separator" class="menu-separator" role="separator"></div>
    <div v-else class="menu-row">
      <button class="menu-command" role="menuitem" :disabled="entry.item.disabled"
              :aria-haspopup="entry.item.children?.length ? 'menu' : undefined"
              :aria-expanded="entry.item.children?.length ? isOpen(entry.index) : undefined"
              @mouseenter="hover(entry.index)" @click.stop="select(entry.index)"
              @keydown="itemKey($event, entry.index)">
        <svg v-if="entry.item.icon" class="menu-symbol" viewBox="0 0 16 16"
             fill="none" stroke="currentColor" stroke-width="1.25"
             stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">
          <path :d="menuIconPaths[entry.item.icon]" />
        </svg>
        <span class="menu-label">{{ entry.item.label }}</span>
        <span v-if="entry.item.shortcut" class="menu-shortcut">{{ entry.item.shortcut }}</span>
        <span v-if="entry.item.children?.length" class="menu-arrow" aria-hidden="true">›</span>
      </button>
      <div v-if="entry.item.children?.length && isOpen(entry.index)" class="menu submenu" role="menu">
        <MenuList :items="entry.item.children" :prefix="[...prefix, entry.index]"
                  :active="active" :set-active="setActive" :activate="activate" />
      </div>
    </div>
  </template>
</template>

<style scoped>
.menu-symbol { width: 14px; height: 14px; flex: none; }
.menu-command:has(.menu-symbol) { gap: 7px; }
</style>
