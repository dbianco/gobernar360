import { expect, it } from 'vitest'

import { makeMe } from '../../test/fixtures'
import { renderApp } from '../../test/render'
import { StatusLight } from './StatusLight'

function light(element: React.ReactElement) {
  const { container } = renderApp(element, { me: makeMe() })
  return container.querySelector<SVGElement>('[data-status]')!
}

it('gives each state a shape and a sign of its own, besides the color', () => {
  const drawn = (['green', 'yellow', 'red'] as const).map((color) => {
    const svg = light(<StatusLight color={color} size={48} />)
    expect(svg).toHaveAttribute('data-status', color)
    const [shape, sign] = svg.querySelectorAll('path')
    expect(shape.getAttribute('fill')).toMatch(new RegExp(`^var\\(--mantine-color-${color}-\\d\\)$`))
    return [shape.getAttribute('d'), sign.getAttribute('d'), sign.getAttribute('stroke')]
  })

  expect(new Set(drawn.map(([shape]) => shape)).size).toBe(3)
  expect(new Set(drawn.map(([, sign]) => sign)).size).toBe(3)
  // Yellow is too light for a white sign.
  expect(drawn.map(([, , ink]) => ink)).toEqual(['#fff', '#212529', '#fff'])
})

it('is measured in rem, so it grows with the letters, and hidden from screen readers', () => {
  const svg = light(<StatusLight color="red" size={48} />)

  expect(svg.style.width).toContain('3rem')
  expect(svg.style.height).toContain('3rem')
  expect(svg).toHaveAttribute('aria-hidden', 'true')
})

it('is an empty dashed circle without a status', () => {
  const svg = light(<StatusLight color={null} size={20} />)

  expect(svg).toHaveAttribute('data-status', 'none')
  expect(svg.querySelector('circle')).toHaveAttribute('stroke-dasharray')
  expect(svg.querySelector('path')).toBeNull()
})
