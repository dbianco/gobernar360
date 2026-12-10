import { Button, CloseButton, FileButton, Group, Image, Paper, Text } from '@mantine/core'
import { IconCamera } from '@tabler/icons-react'
import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'

import { MAX_PHOTOS } from './types'

function Preview(props: { file: File; number: number; onRemove: () => void }) {
  const { t } = useTranslation()
  const image = useRef<HTMLImageElement>(null)
  useEffect(() => {
    const url = URL.createObjectURL(props.file)
    image.current!.src = url
    return () => URL.revokeObjectURL(url)
  }, [props.file])
  return (
    <Paper withBorder pos="relative" p={4}>
      <Image ref={image} alt={t('field.form.photoPreview', { number: props.number })} w={96} h={96} fit="cover" />
      <CloseButton
        variant="default"
        pos="absolute"
        bg="var(--mantine-color-body)"
        top={6}
        right={6}
        aria-label={t('field.form.removePhoto', { number: props.number })}
        onClick={props.onRemove}
      />
    </Paper>
  )
}

/** Photos taken now or already in the phone, up to what an inspection keeps. */
export function PhotosField(props: { files: File[]; onChange: (files: File[]) => void }) {
  const { t } = useTranslation()
  const { files } = props
  return (
    <div role="group" aria-label={t('field.form.photos')}>
      <Text size="sm" fw={500}>
        {t('field.form.photos')}
      </Text>
      <Text size="sm" c="dimmed" mb="xs">
        {t('field.form.tooMany', { max: MAX_PHOTOS })}
      </Text>
      {files.length > 0 && (
        <Group gap="xs" mb="xs">
          {files.map((file, index) => (
            <Preview
              key={`${file.name}-${file.lastModified}-${file.size}`}
              file={file}
              number={index + 1}
              onRemove={() => props.onChange(files.filter((other) => other !== file))}
            />
          ))}
        </Group>
      )}
      {files.length < MAX_PHOTOS && (
        <FileButton
          multiple
          // Asked for these kinds, an iPhone turns its own (HEIC) into one of them.
          accept="image/jpeg,image/png,image/webp"
          onChange={(chosen) => props.onChange([...files, ...chosen].slice(0, MAX_PHOTOS))}
        >
          {(button) => (
            <Button {...button} variant="default" leftSection={<IconCamera size={18} aria-hidden />}>
              {t('field.form.addPhotos')}
            </Button>
          )}
        </FileButton>
      )}
    </div>
  )
}
