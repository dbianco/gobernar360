import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { expect, it } from 'vitest'

import { renderApp, t } from '../../test/render'
import { MapPicker } from './MapPicker'
import { CYCLING, FIRE_STATIONS, LAYERS, makeLayer, NORTE, STANDARD, ZONES } from './testData'
import { MAX_LAYERS } from './colours'
import type { LayerState, MapSelection } from './types'

const seen: MapSelection[] = []

function Picker({ layers = LAYERS }: { layers?: LayerState[] }) {
  const [value, setValue] = useState<MapSelection>({
    background: 'standard',
    zoneIds: [],
    layers: [],
  })
  return (
    <MapPicker
      backgrounds={[STANDARD, CYCLING]}
      zones={ZONES}
      layers={layers}
      value={value}
      onChange={(next) => {
        seen.push(next)
        setValue(next)
      }}
    />
  )
}

function renderPicker(layers?: LayerState[]) {
  seen.length = 0
  renderApp(<Picker layers={layers} />, { me: null })
  return userEvent.setup()
}

const input = () => screen.getByRole('textbox', { name: t('maps.picker.label') })
const option = (name: string) => screen.getByRole('option', { name })
const optionNames = () => screen.queryAllByRole('option').map((element) => element.textContent)
const background = (key: string) => t(`settings.map.backgrounds.${key}.name`)
const chip = (name: string) =>
  screen.queryByRole('button', { name: t('maps.picker.remove', { name }) })

it('typing filters across groups ignoring accents', async () => {
  const user = renderPicker()

  await user.click(input())
  expect(screen.getByText(t('maps.picker.backgrounds'))).toBeInTheDocument()
  expect(screen.getByText(t('maps.picker.zones'))).toBeInTheDocument()
  expect(screen.getByText(t('maps.picker.layers'))).toBeInTheDocument()
  expect(optionNames()).toHaveLength(2 + ZONES.length + LAYERS.length)

  await user.type(input(), 'AR')
  expect(optionNames()).toEqual([
    background('standard'),
    'San Martín',
    'Áreas quemadas 2025',
    'Cuartel de bomberos voluntarios',
  ])

  await user.clear(input())
  await user.type(input(), 'martin')
  expect(optionNames()).toEqual(['San Martín'])
  expect(screen.queryByText(t('maps.picker.layers'))).toBeNull()

  // The group a layer belongs to finds it too.
  await user.clear(input())
  await user.type(input(), 'emergencias')
  expect(optionNames()).toEqual(['Cuartel de bomberos voluntarios'])

  await user.clear(input())
  await user.type(input(), 'zzz')
  expect(optionNames()).toEqual([])
  expect(screen.getByText(t('maps.picker.nothing'))).toBeInTheDocument()
})

it('a background replaces the previous one while zones and layers add chips', async () => {
  const user = renderPicker()
  await user.click(input())
  expect(option(background('standard'))).toHaveAttribute('aria-selected', 'true')

  await user.click(option(background('cyclosm')))
  await user.click(input())
  await user.click(option(NORTE.name))
  await user.click(option('San Martín'))
  await user.click(option('Cursos de agua'))
  await user.click(option('Cuartel de bomberos voluntarios'))

  expect(seen.at(-1)).toEqual({
    background: 'cyclosm',
    zoneIds: [NORTE.id, 'z-3'],
    layers: ['cursos_agua', 'cuartel_bomberos'],
  })
  expect(option(background('cyclosm'))).toHaveAttribute('aria-selected', 'true')
  expect(option(background('standard'))).toHaveAttribute('aria-selected', 'false')
  for (const name of [NORTE.name, 'San Martín', 'Cursos de agua', FIRE_STATIONS.title]) {
    expect(chip(name)).toBeInTheDocument()
  }
  // The background is not a chip: there is always one.
  expect(chip(background('cyclosm'))).toBeNull()
})

it('removing a chip turns it off', async () => {
  const user = renderPicker()
  await user.click(input())
  await user.click(option(NORTE.name))
  await user.click(option('Cursos de agua'))
  await user.click(option('Áreas quemadas 2025'))

  await user.click(chip('Cursos de agua')!)
  await user.click(chip(NORTE.name)!)

  expect(seen.at(-1)).toEqual({
    background: 'standard',
    zoneIds: [],
    layers: ['area_quemada_2025'],
  })
  expect(chip('Cursos de agua')).toBeNull()
  await user.click(input())
  expect(option('Cursos de agua')).toHaveAttribute('aria-selected', 'false')
  expect(option('Áreas quemadas 2025')).toHaveAttribute('aria-selected', 'true')

  // Choosing a chosen one again also turns it off.
  await user.click(option('Áreas quemadas 2025'))
  expect(seen.at(-1)?.layers).toEqual([])
  await user.keyboard('{Escape}')
  expect(screen.queryByRole('option')).toBeNull()
})

it('takes no more layers than it has colours for', async () => {
  const many = Array.from({ length: MAX_LAYERS + 1 }, (_, index) =>
    makeLayer({ key: `layer-${index}`, title: `Capa ${index + 1}` }),
  )
  const user = renderPicker(many)
  await user.click(input())
  for (const layer of many.slice(0, MAX_LAYERS)) await user.click(option(layer.title))

  expect(seen.at(-1)?.layers).toHaveLength(MAX_LAYERS)
  expect(option(`Capa ${MAX_LAYERS + 1}`)).toHaveAttribute('aria-disabled', 'true')
  expect(screen.getByText(t('maps.picker.layersLimit', { count: MAX_LAYERS }))).toBeInTheDocument()
  await user.click(option(`Capa ${MAX_LAYERS + 1}`))
  expect(seen.at(-1)?.layers).toHaveLength(MAX_LAYERS)

  await user.click(option('Capa 1'))
  expect(option(`Capa ${MAX_LAYERS + 1}`)).not.toHaveAttribute('aria-disabled')
})
