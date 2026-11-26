"use client"

import * as React from "react"

// Springs (unit mass). The edge facing the new item pulls ahead, the other follows: the pane stretches like a drop.
// Lower stiffness = slower. Damping sits at about 2 * sqrt(stiffness): no bounce.
const LEAD = { stiffness: 130, damping: 22 }
const TRAIL = { stiffness: 72, damping: 17 }
const STEP_S = 1 / 240

type Edge = "left" | "right" | "top" | "bottom"
const EDGES: Edge[] = ["left", "right", "top", "bottom"]
type Edges = Record<Edge, number>

// Layout box of `el` inside `root` (offsets, so a popup still scaling in does not skew it).
function edgesIn(root: Element, el: HTMLElement): Edges {
  let left = 0
  let top = 0
  let node: HTMLElement | null = el
  while (node && node !== root) {
    left += node.offsetLeft
    top += node.offsetTop
    node = node.offsetParent as HTMLElement | null
  }
  return { left, top, right: left + el.offsetWidth, bottom: top + el.offsetHeight }
}

// One pane of glass behind the picked item of a list; it flows to the next item, and keeps its speed if the pick
// changes on the way. Put it inside a `relative isolate` container. Visible in the glass theme only (globals.css).
export function GlidePane({ selector }: { selector: string }) {
  const ref = React.useRef<HTMLDivElement>(null)

  React.useEffect(() => {
    const pane = ref.current
    const root = pane?.offsetParent
    if (!pane || !root) return
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)")
    const speed: Edges = { left: 0, right: 0, top: 0, bottom: 0 }
    let at: Edges | null = null // null = hidden
    let to: Edges | null = null
    let picked: HTMLElement | null = null
    let down = true
    let readFrame = 0
    let moveFrame = 0
    let before = 0

    const paint = (e: Edges) => {
      pane.style.transform = `translate(${e.left}px, ${e.top}px)`
      pane.style.width = `${e.right - e.left}px`
      pane.style.height = `${e.bottom - e.top}px`
    }
    const settle = (e: Edges) => {
      cancelAnimationFrame(moveFrame)
      moveFrame = 0
      at = { ...e }
      EDGES.forEach((k) => (speed[k] = 0))
      paint(at)
    }
    const move = (now: number) => {
      moveFrame = 0
      if (!at || !to) return
      // A long gap (hidden tab, busy page) must not make the spring jump.
      let left = Math.min((now - before) / 1000, 1 / 8)
      before = now
      for (; left > 0; left -= STEP_S) {
        const dt = Math.min(left, STEP_S)
        for (const k of EDGES) {
          const leads = k === "left" || k === "right" || (k === "bottom") === down
          const { stiffness, damping } = leads ? LEAD : TRAIL
          speed[k] += ((to[k] - at[k]) * stiffness - speed[k] * damping) * dt
          at[k] += speed[k] * dt
        }
      }
      const { at: a, to: t } = { at, to }
      if (EDGES.every((k) => Math.abs(t[k] - a[k]) < 0.1 && Math.abs(speed[k]) < 2)) settle(t)
      else {
        paint(a)
        moveFrame = requestAnimationFrame(move)
      }
    }

    const read = () => {
      const target = root.querySelector<HTMLElement>(selector)
      if (!target || !target.offsetHeight) {
        pane.style.opacity = "0"
        at = null
        picked = null
        return
      }
      const next = edgesIn(root, target)
      const moved = target !== picked
      picked = target
      pane.style.opacity = "1"
      pane.style.borderRadius = getComputedStyle(target).borderRadius
      to = next
      // First show, or the same item pushed around by layout: follow at once. A new item: flow there.
      if (!at || reduced.matches || (!moved && !moveFrame)) return settle(next)
      if (moved) down = next.top > at.top
      if (!moveFrame) {
        before = performance.now()
        moveFrame = requestAnimationFrame(move)
      }
    }
    const schedule = () => {
      cancelAnimationFrame(readFrame)
      readFrame = requestAnimationFrame(read)
    }

    read()
    const mutations = new MutationObserver(schedule)
    mutations.observe(root, { subtree: true, childList: true, attributes: true, attributeFilter: ["data-highlighted", "data-selected", "data-active"] })
    // A group folding above, or the sidebar collapsing, moves the item without touching its attributes.
    const sizes = new ResizeObserver(schedule)
    sizes.observe(root)
    Array.from(root.children).forEach((child) => child !== pane && sizes.observe(child))
    return () => {
      cancelAnimationFrame(readFrame)
      cancelAnimationFrame(moveFrame)
      mutations.disconnect()
      sizes.disconnect()
    }
  }, [selector])

  return <div ref={ref} aria-hidden className="glide-pane" />
}
