import { Alert, Stack, Text } from '@mantine/core'
import { lazy, Suspense, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { errorMessage } from '../../platform/errorMessage'
import { formatDateTime } from '../../platform/format'
import { useMapBackground, useZones, type View } from '../../platform/geo/api'
import { boundsOfZones } from '../../platform/geo/geometry'
import { MapLoader } from '../../platform/geo/MapLoader'
import { useBackgrounds, useLayerFeatures, useLayerStates, useLoadLayer } from './api'
import { assignSlots, colourOf, type Slots } from './colours'
import { MapPicker } from './MapPicker'
import type { LayerState, MapSelection } from './types'

const MapsMap = lazy(() => import('./MapsMap'))

/** Where a chosen layer stands, in words: loading, failed, empty, old or cut short. */
function LayerNotes(props: { layer: LayerState; bbox: string | null; asking: boolean }) {
  const { t } = useTranslation()
  const { layer, bbox } = props
  const name = layer.title
  const { data } = useLayerFeatures(layer.key, bbox, layer.fetched_at)
  const notes: string[] = []
  if (props.asking || layer.status === 'loading') notes.push(t('maps.layer.loading', { name }))
  else if (layer.status === 'failed')
    notes.push(
      t('maps.layer.failed', { name, reason: t(`maps.errors.${layer.error_code ?? 'unknown'}`) }),
    )
  if (layer.stale && layer.fetched_at)
    notes.push(t('maps.layer.stale', { name, date: formatDateTime(layer.fetched_at) }))
  // Not loaded once asked for: facilities the municipality never imported.
  const nothing = layer.status === 'not_loaded' && !props.asking
  if (nothing || (layer.status === 'ready' && data?.features.length === 0))
    notes.push(t('maps.layer.empty', { name }))
  if (data?.truncated) notes.push(t('maps.layer.truncated', { name }))
  return notes.map((note) => (
    <Text key={note} size="sm" c="dimmed">
      {note}
    </Text>
  ))
}

/** The municipality's map, with the backgrounds, zones and public layers it can show. */
export function MapsPage() {
  const { t } = useTranslation()
  const zones = useZones()
  const municipality = useMapBackground()
  const backgrounds = useBackgrounds()
  const [chosen, setChosen] = useState<MapSelection | null>(null)
  const [slots, setSlots] = useState<Slots>({})
  const [view, setView] = useState<View | null>(null)
  // At first, the municipality's background and all of its zones.
  const selection: MapSelection = chosen ?? {
    background: null,
    zoneIds: (zones.data ?? []).map((zone) => zone.id),
    layers: [],
  }
  const states = useLayerStates(selection.layers)
  const load = useLoadLayer()
  const [asking, setAsking] = useState<string[]>([])

  const nextSlots = assignSlots(selection.layers, slots)
  if (nextSlots !== slots) setSlots(nextSlots)

  const failed = [zones, municipality, backgrounds, states].find((query) => query.isError)
  if (failed) return <Alert color="red">{errorMessage(failed.error)}</Alert>
  if (!zones.data || !municipality.data || !backgrounds.data || !states.data)
    return <MapLoader />

  const backgroundKey = selection.background ?? municipality.data.background.key
  const background = {
    background:
      backgrounds.data.find((offered) => offered.key === backgroundKey) ??
      municipality.data.background,
    api_key: municipality.data.api_key,
  }
  const layers = states.data
    .filter((layer) => selection.layers.includes(layer.key))
    .map((layer) => ({ layer, colour: colourOf(nextSlots, layer.key) }))
  const bbox = view?.bbox ?? null

  const change = (next: MapSelection) => {
    for (const key of next.layers.filter((key) => !selection.layers.includes(key))) {
      setAsking((keys) => [...keys, key])
      load.mutate(key, {
        onSettled: () => setAsking((keys) => keys.filter((other) => other !== key)),
      })
    }
    setChosen(next)
  }

  return (
    <Stack>
      <MapPicker
        backgrounds={backgrounds.data}
        zones={zones.data}
        layers={states.data}
        value={{ ...selection, background: backgroundKey }}
        onChange={change}
        colours={Object.fromEntries(layers.map(({ layer, colour }) => [layer.key, colour]))}
      />
      {load.isError && <Alert color="red">{errorMessage(load.error)}</Alert>}
      {layers.length > 0 && (
        <Stack gap={2} role="status">
          {layers.map(({ layer }) => (
            <LayerNotes
              key={layer.key}
              layer={layer}
              bbox={bbox}
              asking={asking.includes(layer.key)}
            />
          ))}
        </Stack>
      )}
      <Suspense fallback={<MapLoader height={560} />}>
        <MapsMap
          label={t('maps.label')}
          bounds={boundsOfZones(zones.data)}
          background={background}
          zones={zones.data.filter((zone) => selection.zoneIds.includes(zone.id))}
          layers={layers}
          bbox={bbox}
          onView={setView}
        />
      </Suspense>
    </Stack>
  )
}
