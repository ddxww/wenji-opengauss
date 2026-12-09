import { onMounted, onUnmounted, ref } from 'vue'

export function useAnchoredPopover(root, trigger, panel, getScrollArea) {
  const open = ref(false)

  function focusTrigger() {
    trigger.value?.focus({ preventScroll: true })
  }

  function position(event) {
    if (!open.value) return

    const surface = panel.value
    const scrollArea = getScrollArea?.()
    if (scrollArea && event?.type === 'scroll' && event.target === scrollArea) return
    const button = trigger.value.getBoundingClientRect()
    const { clientWidth, clientHeight } = document.documentElement
    const styles = getComputedStyle(surface)
    const gap = parseFloat(styles.getPropertyValue('--dropdown-gap'))
    const gutter = parseFloat(styles.getPropertyValue('--dropdown-gutter'))
    const below = clientHeight - button.bottom - gap - gutter
    const above = button.top - gap - gutter

    surface.style.setProperty('--trigger-width', button.width + 'px')
    const desiredHeight = scrollArea
      ? Math.min(
        parseFloat(styles.getPropertyValue('--popover-max-height')),
        surface.offsetHeight + scrollArea.scrollHeight - scrollArea.clientHeight,
      )
      : surface.scrollHeight + surface.offsetHeight - surface.clientHeight
    const flip = below < desiredHeight && above > below
    surface.style.setProperty('--available-height', Math.max(0, flip ? above : below) + 'px')
    const left = Math.max(gutter, Math.min(button.right - surface.offsetWidth, clientWidth - gutter - surface.offsetWidth))
    const top = flip ? button.top - gap - surface.offsetHeight : button.bottom + gap
    surface.style.insetInlineStart = left + 'px'
    surface.style.insetBlockStart = top + 'px'
    surface.classList.toggle('opens-up', flip)
  }

  function show() {
    panel.value.showPopover()
    open.value = true
    position()
  }

  function close(restoreFocus = false) {
    if (!open.value) return
    open.value = false
    panel.value.hidePopover()
    if (restoreFocus) focusTrigger()
  }

  function closeOutside(event) {
    const target = event.type === 'focusout' ? event.relatedTarget : event.target
    if (open.value && !root.value.contains(target)) close()
  }

  onMounted(() => {
    document.addEventListener('pointerdown', closeOutside, true)
    window.addEventListener('scroll', position, { capture: true, passive: true })
    window.addEventListener('resize', position)
  })

  onUnmounted(() => {
    document.removeEventListener('pointerdown', closeOutside, true)
    window.removeEventListener('scroll', position, true)
    window.removeEventListener('resize', position)
  })

  return { open, show, close, closeOutside, position, focusTrigger }
}
