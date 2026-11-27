import { useMemo } from 'react'

import type { View } from '../../platform/geo/api'
import { GeoMap } from '../../platform/geo/GeoMap'
import type { Bounds } from '../../platform/geo/geometry'
import { ViewWatcher, ZonesLayer } from '../../platform/geo/layers'
import type { ChosenBackground, Zone } from '../../platform/geo/types'
import { LayerOverlay } from './LayerOverlay'
import type { LayerState } from './types'

/** The map of the maps dashboard: a background, the chosen zones and the chosen layers. */
export default function MapsMap(props: {
  label: string
  bounds: Bounds | null
  background: ChosenBackground
  zones: Zone[]
  layers: { layer: LayerState; colour: string }[]
  bbox: string | null
  onView: (view: View) => void
}) {
  const drawnZones = useMemo(
    () => props.zones.map(({ id, name, boundary }) => ({ id, boundary, label: name })),
    [props.zones],
  )
  return (
    <GeoMap label={props.label} bounds={props.bounds} height={560} background={props.background}>
      <ZonesLayer zones={drawnZones} />
      {props.layers.map(({ layer, colour }) => (
        <LayerOverlay key={layer.key} layer={layer} bbox={props.bbox} colour={colour} />
      ))}
      <ViewWatcher onChange={props.onView} />
    </GeoMap>
  )
}
