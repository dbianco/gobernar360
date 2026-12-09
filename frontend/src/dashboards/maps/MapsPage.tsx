import { Alert, Box, Group, Stack, Text } from '@mantine/core'
import type { Map as LeafletMap } from 'leaflet'
import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { errorMessage } from '../../platform/errorMessage'
import { formatDateTime } from '../../platform/format'
import { useMapBackground, useZones, type View } from '../../platform/geo/api'
import { boundsOfZones } from '../../platform/geo/geometry'
import { MapLoader } from '../../platform/geo/MapLoader'
import { useBackgrounds, useLayerFeatures, useLayerStates, useLoadLayer } from './api'
import { assignSlots, colourOf, type Slots } from './colours'
import { useAuth } from '../../platform/authContext'
import { CaptureButton } from './CaptureButton'
import { MapPicker } from './MapPicker'
import type { LayerState, MapSelection, Skipped, ViewOut, ViewState } from './types'
import { ViewsMenu } from './ViewsMenu'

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

/** What an opened view pointed at that is no longer there. */
function SkippedNotice({ skipped }: { skipped: Skipped }) {
  const { t } = useTranslation()
  const lines = [
    skipped.zones > 0 && t('maps.views.skippedZones', { count: skipped.zones }),
    skipped.layers > 0 && t('maps.views.skippedLayers', { count: skipped.layers }),
    skipped.background && t('maps.views.skippedBackground'),
  ].filter(Boolean)
  if (lines.length === 0) return null
  return (
    <Alert color="yellow" role="status" aria-label={t('maps.views.skippedLabel')}>
      {lines.join(' ')}
    </Alert>
  )
}

/** The municipality's map, with the backgrounds, zones and public layers it can show. */
export function MapsPage(props: { view?: ViewOut }) {
  const { t } = useTranslation()
  const opened = props.view
  const { me } = useAuth()
  const municipalityName =
    me?.memberships.find(({ municipality }) => municipality.id === me.active_municipality_id)
      ?.municipality.name ?? ''
  const place = opened && { centre: opened.state.center, zoom: opened.state.zoom }
  const zones = useZones()
  const municipality = useMapBackground()
  const backgrounds = useBackgrounds()
  // An opened view brings its own choice: the default must not take its place.
  const [chosen, setChosen] = useState<MapSelection | null>(
    opened
      ? {
          background: opened.state.background,
          zoneIds: opened.state.zone_ids,
          layers: opened.state.layers,
        }
      : null,
  )
  const [leaflet, setLeaflet] = useState<LeafletMap | null>(null)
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

  // The layers of an opened view are asked for once, as when they are chosen by hand.
  const asked = useRef(false)
  useEffect(() => {
    if (asked.current || !opened || !states.data) return
    asked.current = true
    for (const layer of states.data) {
      if (opened.state.layers.includes(layer.key) && layer.status === 'not_loaded')
        load.mutate(layer.key)
    }
  }, [opened, states.data, load])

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

  const capture = (): ViewState => {
    const centre = leaflet?.getCenter()
    return {
      version: 1,
      background: selection.background,
      zone_ids: selection.zoneIds,
      layers: selection.layers,
      center: [centre?.lat ?? 0, centre?.lng ?? 0],
      zoom: leaflet?.getZoom() ?? 0,
    }
  }

  return (
    <Stack>
      {opened && <Text fw={500}>{opened.name}</Text>}
      {opened && <SkippedNotice skipped={opened.skipped} />}
      <Group align="flex-end">
        <Box flex="1 1 20rem" miw={0}>
          <MapPicker
            backgrounds={backgrounds.data}
            zones={zones.data}
            layers={states.data}
            value={{ ...selection, background: backgroundKey }}
            onChange={change}
            colours={Object.fromEntries(layers.map(({ layer, colour }) => [layer.key, colour]))}
          />
        </Box>
        <CaptureButton map={leaflet} title={opened?.name ?? ''} municipality={municipalityName} />
        <ViewsMenu capture={capture} />
      </Group>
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
          onMap={setLeaflet}
          place={place}
        />
      </Suspense>
    </Stack>
  )
}
