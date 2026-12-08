import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'

import { GeoMap } from '../../platform/geo/GeoMap'
import { boundsOf } from '../../platform/geo/geometry'
import { ClickCatcher, type DrawnMarker, GoTo, MarkersLayer } from '../../platform/geo/layers'
import type { Position } from '../../platform/geo/types'
import type { ComplaintFormInfo } from './api'

/** Where the problem is: touching the map marks it. */
export default function PlaceMap(props: {
  form: ComplaintFormInfo
  position: Position | null
  /** Where the phone said it is: the map goes there. */
  found: Position | null
  onChange: (position: Position) => void
}) {
  const { t } = useTranslation()
  const { form, position, found, onChange } = props
  const label = (key: string) => t(`public.complaints.${key}`)
  const name = label('mark')
  const background = useMemo(
    () => ({ background: form.background, api_key: null }),
    [form.background],
  )
  const markers = useMemo(
    (): DrawnMarker[] =>
      position ? [{ key: 'place', position, name, kind: 'pin', onDrag: onChange }] : [],
    [position, name, onChange],
  )
  const near = useMemo(() => (found ? boundsOf([found]) : null), [found])
  return (
    <GeoMap
      label={label('map')}
      bounds={(position && boundsOf([position])) ?? form.bounds}
      height={320}
      drawing
      background={background}
      failure={label('mapFailed')}
    >
      <MarkersLayer markers={markers} />
      <ClickCatcher onClick={onChange} />
      <GoTo bounds={near} />
    </GeoMap>
  )
}
