import { Anchor, Button, Group, Paper, Stack, Text } from '@mantine/core'
import { IconCheck, IconCopy, IconDownload } from '@tabler/icons-react'
import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { encode } from 'uqr'

import { useCopy } from './useCopy'

/** Side of the picture that is downloaded: sharp on a printed page. */
const PICTURE_SIDE = 1200
/** White modules around it, without which phones do not read it. */
const BORDER = 4

/** A public address of the municipality, to be copied or printed as a QR code for a poster. */
export function SharePanel(props: { path: string; /** Of the file, without its extension. */ name: string }) {
  const { t } = useTranslation()
  const { copied, copy } = useCopy()
  const link = window.location.origin + props.path
  // Still read with a sixth of it worn out or covered, as a poster ends up.
  const code = useMemo(() => encode(link, { border: BORDER, ecc: 'M' }), [link])
  const squares = useMemo(
    () =>
      code.data
        .flatMap((row, y) => row.map((dark, x) => (dark ? `M${x} ${y}h1v1h-1z` : '')))
        .join(''),
    [code],
  )

  function download() {
    const canvas = document.createElement('canvas')
    // Whole pixels for each module, or its edges would be blurred.
    const size = Math.floor(PICTURE_SIDE / code.size)
    canvas.width = canvas.height = size * code.size
    const pen = canvas.getContext('2d')!
    pen.fillStyle = '#fff'
    pen.fillRect(0, 0, canvas.width, canvas.height)
    pen.fillStyle = '#000'
    code.data.forEach((row, y) =>
      row.forEach((dark, x) => dark && pen.fillRect(x * size, y * size, size, size)),
    )
    const anchor = document.createElement('a')
    anchor.href = canvas.toDataURL('image/png')
    anchor.download = `${props.name}.png`
    anchor.click()
  }

  return (
    <Paper withBorder p="md">
      <Group gap="lg" align="center">
        {/* Black on white in both themes, as the phones that read it expect. */}
        <svg
          viewBox={`0 0 ${code.size} ${code.size}`}
          width={132}
          height={132}
          role="img"
          aria-label={t('share.qr')}
          style={{ background: '#fff', borderRadius: 8 }}
        >
          <path d={squares} fill="#000" shapeRendering="crispEdges" />
        </svg>
        <Stack gap="xs" flex={1} miw={220}>
          <Text size="sm">{t('share.address')}</Text>
          <Anchor size="sm" href={props.path} target="_blank" style={{ overflowWrap: 'anywhere' }}>
            {link}
          </Anchor>
          <Group gap="xs">
            <Button
              size="xs"
              variant="default"
              leftSection={
                copied ? <IconCheck size={16} aria-hidden /> : <IconCopy size={16} aria-hidden />
              }
              onClick={() => void copy(link)}
            >
              {t(copied ? 'share.copied' : 'share.copy')}
            </Button>
            <Button
              size="xs"
              variant="default"
              leftSection={<IconDownload size={16} aria-hidden />}
              onClick={download}
            >
              {t('share.downloadQr')}
            </Button>
          </Group>
        </Stack>
      </Group>
    </Paper>
  )
}
