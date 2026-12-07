<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import type { MenuNode } from './menu'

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
const panel = ref<HTMLElement>()
const flipLeft = ref(false)
const verticalShift = ref(0)
const scrollable = ref(false)

function isOpen(index: number) {
  return openIndex.value === index
}

function setPanel(element: Element | { $el?: Element } | null) {
  if (element instanceof HTMLElement) panel.value = element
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

watch(openIndex, async index => {
  if (index < 0) return
  flipLeft.value = false
  verticalShift.value = 0
  scrollable.value = false
  await nextTick()
  let rect = panel.value?.getBoundingClientRect()
  if (!rect) return
  if (rect.right > window.innerWidth - 4) {
    flipLeft.value = true
    await nextTick()
    rect = panel.value?.getBoundingClientRect()
    if (!rect) return
  }
  const margin = 4
  if (rect.height > window.innerHeight - margin * 2) {
    scrollable.value = true
    await nextTick()
    rect = panel.value?.getBoundingClientRect()
    if (!rect) return
  }
  if (rect.bottom > window.innerHeight - margin) {
    verticalShift.value = Math.max(margin - rect.top, window.innerHeight - margin - rect.bottom)
  } else if (rect.top < margin) {
    verticalShift.value = margin - rect.top
  }
})
</script>

<template>
  <template v-for="entry in visible" :key="entry.index">
    <div v-if="entry.item.separator" class="menu-separator" role="separator"></div>
    <div v-else class="menu-row">
      <button class="menu-command" role="menuitem" :disabled="entry.item.disabled"
              :aria-haspopup="entry.item.children?.length ? 'menu' : undefined"
              :aria-expanded="entry.item.children?.length ? isOpen(entry.index) : undefined"
              @mouseenter="hover(entry.index)" @click.stop="select(entry.index)">
        <span class="menu-label">{{ entry.item.label }}</span>
        <span v-if="entry.item.shortcut" class="menu-shortcut">{{ entry.item.shortcut }}</span>
        <span v-if="entry.item.children?.length" class="menu-arrow" aria-hidden="true">›</span>
      </button>
      <div v-if="entry.item.children?.length && isOpen(entry.index)" :ref="setPanel"
           class="menu submenu"
           :class="{ 'flip-left': flipLeft, scrollable }"
           :style="verticalShift ? { transform: `translateY(${verticalShift}px)` } : undefined" role="menu">
        <MenuList :items="entry.item.children" :prefix="[...prefix, entry.index]"
                  :active="active" :set-active="setActive" :activate="activate" />
      </div>
    </div>
  </template>
</template>
