import { expect, it } from 'vitest'

import { assignSlots, colourOf, LAYER_COLOURS, MAX_LAYERS } from './colours'

it('keeps the colour of a layer while it stays chosen and gives a new one the first free', () => {
  const first = assignSlots(['a', 'b', 'c'], {})
  expect(first).toEqual({ a: 0, b: 1, c: 2 })

  const without = assignSlots(['a', 'c'], first)
  expect(without).toEqual({ a: 0, c: 2 })
  expect(assignSlots(['a', 'c', 'd'], without)).toEqual({ a: 0, c: 2, d: 1 })
  expect(colourOf(without, 'c')).toBe(LAYER_COLOURS[2])
  // One that has none yet is drawn in the first until it gets its own.
  expect(colourOf(without, 'e')).toBe(LAYER_COLOURS[0])
})

it('answers the same slots when nothing changes', () => {
  const slots = assignSlots(['a', 'b'], {})
  expect(assignSlots(['b', 'a'], slots)).toBe(slots)
  expect(assignSlots([], {})).toEqual({})
})

it('never repeats a colour', () => {
  const keys = Array.from({ length: MAX_LAYERS + 1 }, (_, index) => `layer-${index}`)
  const slots = assignSlots(keys, {})
  expect(Object.keys(slots)).toHaveLength(MAX_LAYERS)
  expect(new Set(Object.values(slots)).size).toBe(MAX_LAYERS)
  expect(slots[`layer-${MAX_LAYERS}`]).toBeUndefined()
})
