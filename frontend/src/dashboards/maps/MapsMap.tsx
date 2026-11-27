import type { Map as LeafletMap } from 'leaflet'
import { useEffect, useMemo } from 'react'

import type { View } from '../../platform/geo/api'
import { GeoMap } from '../../platform/geo/GeoMap'
import type { Bounds } from '../../platform/geo/geometry'
import { useLeafletMap } from '../../platform/geo/mapContext'
import { ViewWatcher, ZonesLayer } from '../../platform/geo/layers'
import type { ChosenBackground, Zone } from '../../platform/geo/types'
import { LayerOverlay } from './LayerOverlay'
import type { LayerState } from './types'

/** Hands the Leaflet map over, so that its centre and zoom can be read when a view is saved. */
function MapHandle({ onMap }: { onMap: (map: LeafletMap | null) => void }) {
  const map = useLeafletMap()
  useEffect(() => {
    onMap(map)
    return () => onMap(null)
  }, [map, onMap])
  return null
}

/** Puts the map where a saved view left it. */
function Place({ centre, zoom }: { centre: [number, number]; zoom: number }) {
  const map = useLeafletMap()
  useEffect(() => {
    map.setView(centre, zoom, { animate: false })
  }, [map, centre, zoom])
  return null
}

/** The map of the maps dashboard: a background, the chosen zones and the chosen layers. */
export default function MapsMap(props: {
  label: string
  bounds: Bounds | null
  background: ChosenBackground
  zones: Zone[]
  layers: { layer: LayerState; colour: string }[]
  bbox: string | null
  onView: (view: View) => void
  onMap: (map: LeafletMap | null) => void
  /** Where an opened view left the map; at first the zones are fitted. */
  place?: { centre: [number, number]; zoom: number }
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
      <MapHandle onMap={props.onMap} />
      {props.place && <Place centre={props.place.centre} zoom={props.place.zoom} />}
    </GeoMap>
  )
}
