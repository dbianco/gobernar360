import { Button, CloseButton, FileButton, Group, Image, Paper, Text } from '@mantine/core'
import { IconCamera } from '@tabler/icons-react'
import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'

function Preview(props: { file: File; number: number; onRemove: () => void }) {
  const { t } = useTranslation()
  const { file } = props
  const image = useRef<HTMLImageElement>(null)
  useEffect(() => {
    const url = URL.createObjectURL(file)
    image.current!.src = url
    return () => URL.revokeObjectURL(url)
  }, [file])
  const name = t('public.complaints.photo', { number: props.number })
  return (
    <Paper withBorder pos="relative" p={4}>
      <Image ref={image} alt={name} w={96} h={96} fit="cover" />
      <CloseButton
        variant="default"
        pos="absolute"
        bg="var(--mantine-color-body)"
        top={6}
        right={6}
        aria-label={t('public.complaints.removePhoto', { number: props.number })}
        onClick={props.onRemove}
      />
    </Paper>
  )
}

/** Photos taken now or already in the phone, as many as the municipality keeps. */
export function PhotoPicker(props: {
  files: File[]
  max: number
  onChange: (files: File[]) => void
}) {
  const { t } = useTranslation()
  const { files, max } = props
  const label = (key: string, options = {}) => t(`public.complaints.${key}`, options)
  return (
    <div role="group" aria-label={label('photos')}>
      <Text size="sm" fw={500}>
        {label('photos')}
      </Text>
      <Text size="sm" c="dimmed" mb="xs">
        {label('photosHint', { count: max })}
      </Text>
      {files.length > 0 && (
        <Group gap="xs" mb="xs">
          {files.map((file, index) => (
            <Preview
              // Adding or removing one does not load the others again.
              key={`${file.name}-${file.lastModified}-${file.size}`}
              file={file}
              number={index + 1}
              onRemove={() => props.onChange(files.filter((other) => other !== file))}
            />
          ))}
        </Group>
      )}
      {files.length < max && (
        <FileButton
          multiple
          // Asked for these kinds, an iPhone turns its own (HEIC) into one of them.
          accept="image/jpeg,image/png,image/webp"
          onChange={(chosen) => {
            const known = new Set(files.map((file) => `${file.name}-${file.lastModified}`))
            const fresh = chosen.filter((file) => !known.has(`${file.name}-${file.lastModified}`))
            props.onChange([...files, ...fresh].slice(0, max))
          }}
        >
          {(button) => (
            <Button {...button} variant="default" leftSection={<IconCamera size={18} aria-hidden />}>
              {label('addPhoto')}
            </Button>
          )}
        </FileButton>
      )}
    </div>
  )
}
