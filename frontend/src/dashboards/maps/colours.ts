/**
 * The colours of the layers, in a fixed order: the default categorical palette of the dataviz
 * rules, whose adjacent pairs stay apart for colour-blind readers (checked with its
 * validate_palette.js, light mode). Three of them are under 3:1 against a light map, so a
 * layer's colour is never all that names it: its chip and its popups say which it is.
 */
export const LAYER_COLOURS = [
  '#2a78d6',
  '#eb6834',
  '#1baf7a',
  '#eda100',
  '#e87ba4',
  '#008300',
  '#6250d6',
  '#e34948',
] as const

/** No more layers than colours: a ninth would have to repeat one. */
export const MAX_LAYERS = LAYER_COLOURS.length

export type Slots = Record<string, number>

/**
 * Which colour each chosen layer wears. A layer keeps its colour while it stays chosen, and a
 * new one takes the first that is free, so removing one repaints none of the others.
 * Returns `previous` itself when nothing changes.
 */
export function assignSlots(layers: string[], previous: Slots): Slots {
  const kept = Object.fromEntries(
    Object.entries(previous).filter(([key]) => layers.includes(key)),
  )
  const taken = new Set(Object.values(kept))
  for (const key of layers) {
    if (key in kept) continue
    const free = LAYER_COLOURS.findIndex((_, slot) => !taken.has(slot))
    if (free < 0) break
    kept[key] = free
    taken.add(free)
  }
  const same =
    Object.keys(kept).length === Object.keys(previous).length &&
    Object.entries(kept).every(([key, slot]) => previous[key] === slot)
  return same ? previous : kept
}

export const colourOf = (slots: Slots, key: string) => LAYER_COLOURS[slots[key] ?? 0]
