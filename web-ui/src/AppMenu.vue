<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref } from 'vue'
import MenuList from './MenuList.vue'
import type { MenuDefinition, MenuNode } from './menu'

defineProps<{ menus: MenuDefinition[] }>()

const root = ref<HTMLElement>()
const active = ref<number[]>([])
const topPanel = ref<HTMLElement>()
const flipRight = ref(false)
const flipUp = ref(false)

function close() {
  active.value = []
}

function toggleTop(index: number) {
  active.value = active.value[0] === index ? [] : [index]
}

function hoverTop(index: number) {
  if (active.value.length && active.value[0] !== index) {
    active.value = [index]
    measure()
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
  close()
  item.action()
}

function measure() {
  flipRight.value = flipUp.value = false
  if (!active.value.length) return
  void nextTick(() => {
    const rect = topPanel.value?.getBoundingClientRect()
    if (!rect) return
    if (rect.right > window.innerWidth - 4) flipRight.value = true
    if (rect.bottom > window.innerHeight - 4) flipUp.value = true
  })
}

function outside(event: PointerEvent) {
  if (root.value && !root.value.contains(event.target as Node)) close()
}

function escape(event: KeyboardEvent) {
  if (event.key !== 'Escape' || !active.value.length) return
  event.preventDefault()
  close()
  ;(root.value?.querySelector('.menu-trigger[aria-expanded="true"]') as HTMLElement | null)?.focus()
}

onMounted(() => {
  document.addEventListener('pointerdown', outside)
  document.addEventListener('keydown', escape, true)
})
onUnmounted(() => {
  document.removeEventListener('pointerdown', outside)
  document.removeEventListener('keydown', escape, true)
})
</script>

<template>
  <nav ref="root" aria-label="应用菜单" class="app-menu" @keydown.esc.stop.prevent="close">
    <div v-for="(menu, index) in menus" :key="menu.label" class="menu-root"
         @mouseenter="hoverTop(index)">
      <button class="menu-trigger" :aria-expanded="active[0] === index"
              aria-haspopup="menu" @click.stop="toggleTop(index); measure()">
        {{ menu.label }}
      </button>
      <div v-if="active[0] === index" :ref="setTopPanel" class="menu top-menu"
           :class="{ 'flip-right': flipRight, 'flip-up': flipUp }" role="menu">
        <MenuList :items="menu.items" :prefix="[index]" :active="active"
                  :set-active="setActive" :activate="activate" />
      </div>
    </div>
  </nav>
</template>
