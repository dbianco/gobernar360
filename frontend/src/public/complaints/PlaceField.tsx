import { Button, Group, Stack, Text } from '@mantine/core'
import { IconCurrentLocation, IconMapPin } from '@tabler/icons-react'
import { lazy, Suspense, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { MapLoader } from '../../platform/geo/MapLoader'
import type { Position } from '../../platform/geo/types'
import type { ComplaintFormInfo } from './api'

const PlaceMap = lazy(() => import('./PlaceMap'))

const WAIT_MS = 15_000
const rounded = (value: number) => Number(value.toFixed(6))

/**
 * The place on the map, for whoever wants to mark it: the address alone is enough. The map only
 * opens when asked for, so that it costs no data and does not catch the finger that scrolls.
 */
export function PlaceField(props: {
  form: ComplaintFormInfo
  position: Position | null
  onChange: (position: Position | null) => void
}) {
  const { t } = useTranslation()
  const { form, position, onChange } = props
  const [open, setOpen] = useState(false)
  const [found, setFound] = useState<Position | null>(null)
  const [looking, setLooking] = useState(false)
  const [failed, setFailed] = useState(false)
  const label = (key: string) => t(`public.complaints.${key}`)

  function locate() {
    setLooking(true)
    setFailed(false)
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        const here: Position = [rounded(coords.longitude), rounded(coords.latitude)]
        setLooking(false)
        setFound(here)
        onChange(here)
        setOpen(true)
      },
      () => {
        setLooking(false)
        setFailed(true)
        setOpen(true)
      },
      { enableHighAccuracy: true, timeout: WAIT_MS },
    )
  }

  return (
    <Stack gap="xs">
      <Group gap="xs">
        {!open && (
          <Button
            variant="default"
            leftSection={<IconMapPin size={18} aria-hidden />}
            onClick={() => setOpen(true)}
          >
            {label('openMap')}
          </Button>
        )}
        {'geolocation' in navigator && (
          <Button
            variant="default"
            loading={looking}
            leftSection={<IconCurrentLocation size={18} aria-hidden />}
            onClick={locate}
          >
            {label('locate')}
          </Button>
        )}
        {position && (
          <Button variant="subtle" onClick={() => onChange(null)}>
            {label('removeMark')}
          </Button>
        )}
      </Group>
      {failed && (
        <Text size="sm" role="alert">
          {label('locateFailed')}
        </Text>
      )}
      {open && (
        <>
          <Text size="sm" c="dimmed" role="status">
            {label(position ? 'marked' : 'touchMap')}
          </Text>
          <Suspense fallback={<MapLoader height={320} />}>
            <PlaceMap form={form} position={position} found={found} onChange={onChange} />
          </Suspense>
        </>
      )}
    </Stack>
  )
}
