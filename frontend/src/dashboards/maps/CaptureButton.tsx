import { Alert, Button, Group } from '@mantine/core'
import { IconCamera } from '@tabler/icons-react'
import type { Map as LeafletMap } from 'leaflet'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { capture, CaptureBlockedError, fileName } from './capture'

type Outcome = null | 'blocked' | 'failed'

/** Downloads a PNG of the map; offers one without the background when the browser refuses. */
export function CaptureButton(props: {
  map: LeafletMap | null
  /** The saved view's name, if the map is one. */
  title: string
  municipality: string
}) {
  const { t } = useTranslation()
  const [working, setWorking] = useState(false)
  const [outcome, setOutcome] = useState<Outcome>(null)

  const download = async (withBackground: boolean) => {
    if (!props.map) return
    setWorking(true)
    setOutcome(null)
    try {
      const date = new Date()
      const blob = await capture(props.map, {
        title: props.title,
        municipality: props.municipality,
        date,
        withBackground,
      })
      const link = document.createElement('a')
      const address = URL.createObjectURL(blob)
      link.href = address
      link.download = fileName(props.municipality, date)
      link.click()
      URL.revokeObjectURL(address)
    } catch (error) {
      setOutcome(error instanceof CaptureBlockedError ? 'blocked' : 'failed')
    } finally {
      setWorking(false)
    }
  }

  return (
    <>
      <Button
        variant="default"
        leftSection={<IconCamera size={16} />}
        loading={working}
        disabled={!props.map}
        onClick={() => download(true)}
      >
        {t('maps.capture.button')}
      </Button>
      {outcome === 'blocked' && (
        <Alert color="yellow" role="status">
          <Group justify="space-between" wrap="nowrap">
            {t('maps.capture.blocked')}
            <Button size="xs" variant="default" onClick={() => download(false)}>
              {t('maps.capture.withoutBackground')}
            </Button>
          </Group>
        </Alert>
      )}
      {outcome === 'failed' && (
        <Alert color="red" role="alert">
          {t('maps.capture.failed')}
        </Alert>
      )}
    </>
  )
}
