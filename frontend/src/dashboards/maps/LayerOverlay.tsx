import L from 'leaflet'
import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'

import { toLatLng } from '../../platform/geo/latLng'
import { useLeafletMap } from '../../platform/geo/mapContext'
import type { Position } from '../../platform/geo/types'
import { useLayerFeatures } from './api'
import type { LayerFeature, LayerState } from './types'

const POINT = 16

/** Leaflet takes strings for HTML, and these come from somebody else's service. */
function line(tag: string, text: string): HTMLElement {
  const element = document.createElement(tag)
  element.textContent = text
  return element
}

/** `vacant_share` as "Vacant share", for a property the web app has no label for yet. */
const humanised = (name: string) => {
  const words = name.replace(/_/g, ' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
}

/** Draws a layer's features inside the visible area, each telling its properties when pressed. */
export function LayerOverlay(props: { layer: LayerState; bbox: string | null; colour: string }) {
  const { layer, bbox, colour } = props
  const { t } = useTranslation()
  const map = useLeafletMap()
  const { data } = useLayerFeatures(layer.key, bbox, layer.fetched_at)
  const credit = t('maps.attribution')

  useEffect(() => {
    map.attributionControl.addAttribution(credit)
    return () => {
      map.attributionControl.removeAttribution(credit)
    }
  }, [map, credit])

  useEffect(() => {
    const popupOf = (feature: LayerFeature) => {
      const popup = document.createElement('div')
      popup.append(line('strong', layer.title))
      for (const [name, value] of Object.entries(feature.properties)) {
        const label = t(`maps.properties.${name}`, { defaultValue: humanised(name) })
        popup.append(line('div', t('maps.popup.property', { label, value })))
      }
      popup.append(line('small', t('maps.popup.source')))
      return popup
    }
    const group = L.featureGroup()
    for (const feature of data?.features ?? []) {
      const geometry = feature.geometry
      if (geometry.type === 'Point') {
        const name = t('maps.popup.mark', {
          layer: layer.title,
          name: feature.properties.name ?? layer.title,
        })
        const dot = document.createElement('span')
        Object.assign(dot.style, {
          display: 'block',
          width: `${POINT}px`,
          height: `${POINT}px`,
          borderRadius: '50%',
          background: colour,
          // The ring keeps marks that touch apart.
          border: '2px solid #fff',
          boxSizing: 'border-box',
        })
        const marker = L.marker(toLatLng(geometry.coordinates as Position), {
          icon: L.divIcon({ className: '', html: dot, iconSize: [POINT, POINT] }),
          title: name,
        })
        marker.bindPopup(popupOf(feature), { closeButton: false })
        marker.on('add', () => {
          const element = marker.getElement()
          element?.setAttribute('aria-label', name)
          element?.addEventListener('keydown', (event) => {
            if (event.key !== 'Enter' && event.key !== ' ') return
            event.preventDefault()
            marker.openPopup()
          })
        })
        group.addLayer(marker)
        continue
      }
      const shape = L.geoJSON(geometry, {
        style: {
          color: colour,
          // Lines are all there is of them: a little thicker than borders.
          weight: geometry.type.endsWith('LineString') ? 3 : 2,
          fillColor: colour,
          fillOpacity: 0.25,
        },
      })
      shape.bindPopup(popupOf(feature), { closeButton: false })
      group.addLayer(shape)
    }
    group.addTo(map)
    return () => {
      group.remove()
    }
  }, [map, data, layer.title, colour, t])

  return null
}
