import { Alert, FileButton, Group, List, Button, Stack, Text } from '@mantine/core'
import { IconFileImport } from '@tabler/icons-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { api, ApiError } from '../../api/client'
import { errorMessage } from '../errorMessage'
import type { FileError } from '../openData/types'
import { readText } from '../readText'

/** Brings into a table a file in the template of the Province. Nothing is saved. */
export function ReadTemplate<Row>(props: {
  /** Reads the text of the file and answers its rows. */
  url: string
  onRead: (rows: Row[]) => void
}) {
  const { t } = useTranslation()
  const [errors, setErrors] = useState<FileError[]>([])
  const [failure, setFailure] = useState<string | null>(null)

  async function read(file: File | null) {
    if (!file) return
    setErrors([])
    setFailure(null)
    let csv: string
    try {
      csv = await readText(file)
    } catch {
      setFailure(t('openData.upload.unreadable'))
      return
    }
    try {
      props.onRead(await api<Row[]>(props.url, { method: 'POST', body: { csv } }))
    } catch (error) {
      if (error instanceof ApiError && error.code === 'dataset_file_invalid') {
        setErrors((error.details ?? []) as unknown as FileError[])
      } else {
        setFailure(errorMessage(error))
      }
    }
  }

  return (
    <Stack gap="xs">
      <Group gap="sm">
        <FileButton onChange={(file) => void read(file)} accept=".csv,text/csv">
          {(button) => (
            <Button
              {...button}
              variant="default"
              leftSection={<IconFileImport size={18} aria-hidden />}
            >
              {t('transparency.read')}
            </Button>
          )}
        </FileButton>
        <Text size="sm" c="dimmed">
          {t('transparency.readHint')}
        </Text>
      </Group>
      {failure && <Alert color="red">{failure}</Alert>}
      {errors.length > 0 && (
        <Alert color="red" title={t('openData.upload.hasErrors', { count: errors.length })}>
          <List size="sm">
            {errors.map((error, index) => (
              <List.Item key={index}>
                {t('openData.upload.line', { line: error.line })}{' '}
                {t(`openData.upload.errors.${error.code}`, {
                  column: error.column,
                  value: error.value,
                })}
              </List.Item>
            ))}
          </List>
        </Alert>
      )}
    </Stack>
  )
}
