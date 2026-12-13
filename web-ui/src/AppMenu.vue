<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import MenuList from './MenuList.vue'
import type { MenuDefinition, MenuNode } from './menu'

defineProps<{ menus: MenuDefinition[] }>()

const root = ref<HTMLElement>()
const active = ref<number[]>([])
const topPanel = ref<HTMLElement>()


function close() {
  active.value = []
}

function toggleTop(index: number) {
  active.value = active.value[0] === index ? [] : [index]
}

function hoverTop(index: number) {
  if (active.value.length && active.value[0] !== index) {
    active.value = [index]
  }
}

function setActive(path: number[]) {
  active.value = path
}

function setTopPanel(element: Element | { $el?: Element } | null) {
  if (element instanceof HTMLElement) topPanel.value = element
}

function activate(item: MenuNode) {
  if (item.disabled || !item.action) return
  // The native dialog can only restore focus to a trigger that survives closing the menu.
  if (root.value?.contains(document.activeElement)) {
    root.value.querySelector<HTMLElement>('.menu-trigger[aria-expanded="true"]')?.focus({ preventScroll: true })
  }
  close()
  item.action()
}

function measure() {
  const panel = topPanel.value
  if (!active.value.length || !panel?.isConnected) return
  const margin = 4
  const right = window.innerWidth - margin, bottom = window.innerHeight - margin
  const clamp = (left: number, width: number) => Math.max(margin, Math.min(left, right - width))
  // Limit the panel below the menu bar. There is no room above it in a desktop window.
  const trigger = panel.parentElement!.getBoundingClientRect()
  panel.style.maxHeight = `${Math.max(0, bottom - panel.getBoundingClientRect().top)}px`
  panel.style.left = `${clamp(trigger.left, panel.offsetWidth) - trigger.left}px`
  // Fixed flyouts escape the parent's scroll clip. Measure outermost first, including
  // after parent scrolling / zoom changes; on very narrow screens neither side may fit.
  for (const sub of panel.querySelectorAll<HTMLElement>('.submenu')) {
    const row = sub.parentElement!.getBoundingClientRect()
    const left = row.right - 2
    const flipped = row.left + 2 - sub.offsetWidth
    const openRight = left + sub.offsetWidth <= right || (flipped < margin && right - row.right >= row.left - margin)
    sub.style.left = `${clamp(openRight ? left : flipped, sub.offsetWidth)}px`
    sub.style.top = `${Math.max(margin, Math.min(row.top - 5, bottom - sub.offsetHeight))}px`
  }
}
watch(active, measure, { flush: 'post' })

function outside(event: PointerEvent) {
  if (root.value && !root.value.contains(event.target as Node)) close()
}

function escape(event: KeyboardEvent) {
  if (event.key !== 'Escape' || !active.value.length) return
  event.preventDefault()
  close()
  ;(root.value?.querySelector('.menu-trigger[aria-expanded="true"]') as HTMLElement | null)?.focus()
}

function menuKey(event: KeyboardEvent) {
  const triggers = [...(root.value?.querySelectorAll<HTMLElement>('.menu-trigger') ?? [])]
  const current = triggers.indexOf(document.activeElement as HTMLElement)
  if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
    if (current < 0 || !triggers.length) return
    event.preventDefault()
    const next = (current + (event.key === 'ArrowRight' ? 1 : -1) + triggers.length) % triggers.length
    triggers[next].focus()
    if (active.value.length) {
      active.value = [next]
    }
    return
  }
  if (event.key === 'ArrowDown' && current >= 0) {
    event.preventDefault()
    if (active.value[0] !== current) {
      active.value = [current]
    }
    void nextTick(() => {
      topPanel.value?.querySelector<HTMLElement>('.menu-command:not(:disabled)')?.focus()
    })
  }
}

onMounted(() => {
  window.addEventListener('resize', measure)
  document.addEventListener('pointerdown', outside)
  document.addEventListener('keydown', escape, true)
})
onUnmounted(() => {
  window.removeEventListener('resize', measure)
  document.removeEventListener('pointerdown', outside)
  document.removeEventListener('keydown', escape, true)
})
</script>

<template>
  <nav ref="root" aria-label="应用菜单" class="app-menu" @keydown="menuKey"
       @keydown.esc.stop.prevent="close">
    <div v-for="(menu, index) in menus" :key="menu.label" class="menu-root"
         @mouseenter="hoverTop(index)">
      <button class="menu-trigger" :aria-expanded="active[0] === index"
              aria-haspopup="menu" @click.stop="toggleTop(index)">
        {{ menu.label }}
      </button>
      <div v-if="active[0] === index" :ref="setTopPanel" class="menu top-menu"
           :class="{ 'flat-scroll-menu': menu.scrollable }" role="menu" @scroll.capture="measure">
        <MenuList :items="menu.items" :prefix="[index]" :active="active"
                  :set-active="setActive" :activate="activate" />
      </div>
    </div>
  </nav>
</template>

<style scoped>
.flat-scroll-menu { scrollbar-gutter: stable; }
</style>
