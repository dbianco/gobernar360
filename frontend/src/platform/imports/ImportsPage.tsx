import { Alert, Anchor, Button, FileInput, Group, Loader, Paper, SimpleGrid, Stack, Text, Title } from '@mantine/core'
import { IconDownload, IconFileSpreadsheet } from '@tabler/icons-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { downloadUrl } from '../../api/client'
import { errorMessage } from '../errorMessage'
import { useAction } from '../useAction'
import { forgetColumns, KEY, openDraft, templatePath, uploadFile, useKinds } from './api'
import { DraftPanel } from './DraftPanel'
import { ImportHistory } from './ImportHistory'
import type { ImportDraft, ImportKind } from './types'

/** One kind of file: what it is, its template, and where to give one. */
function KindCard(props: {
  dashboardKey: string
  kind: ImportKind
  onUploaded: (draft: ImportDraft) => void
}) {
  const { t } = useTranslation()
  const { kind } = props
  const [file, setFile] = useState<File | null>(null)
  const action = useAction([KEY])
  const label = (key: string, options = {}) => t(`imports.${key}`, options)

  async function upload(chosen: File) {
    const draft = await action.run(() => uploadFile(props.dashboardKey, kind.kind, chosen))
    if (draft) props.onUploaded(draft)
  }

  return (
    <Paper withBorder p="md" component="section" aria-label={kind.name}>
      <Stack gap="sm">
        <Title order={4}>{kind.name}</Title>
        <Text size="sm">{kind.description}</Text>
        <Anchor
          size="sm"
          href={downloadUrl(templatePath(props.dashboardKey, kind.kind))}
          aria-label={label('templateOf', { name: kind.name })}
        >
          <Group gap={6} component="span">
            <IconDownload size={16} aria-hidden />
            {label('template')}
          </Group>
        </Anchor>
        {action.error && <Alert color="red">{action.error}</Alert>}
        <Group align="flex-end" wrap="nowrap">
          <FileInput
            aria-label={label('file', { name: kind.name })}
            placeholder={label('choose')}
            accept=".xlsx,.csv,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            leftSection={<IconFileSpreadsheet size={18} aria-hidden />}
            clearable
            value={file}
            onChange={(value) => {
              setFile(value)
              action.clearError()
            }}
            style={{ flex: 1, minWidth: 0 }}
          />
          <Button
            aria-label={label('uploadNamed', { name: kind.name })}
            disabled={!file}
            loading={action.pending}
            onClick={file ? () => void upload(file) : undefined}
          >
            {label('upload')}
          </Button>
        </Group>
        {kind.templates.length > 0 && (
          <Group gap="xs">
            <Text size="sm" c="dimmed">
              {label('templates')}
            </Text>
            {kind.templates.map((template) => (
              <Button
                key={template.id}
                size="compact-xs"
                variant="default"
                aria-label={label('forgetNamed', { name: template.name })}
                onClick={() => void action.run(() => forgetColumns(template.id))}
                rightSection="×"
              >
                {template.name}
              </Button>
            ))}
          </Group>
        )}
      </Stack>
    </Paper>
  )
}

/**
 * Loads a dashboard's records from spreadsheets: what can be loaded, the file being looked at
 * and what was loaded before. It knows no dashboard: the kinds of file come from the API.
 */
export function ImportsPage(props: {
  dashboardKey: string
  /** Queries to refresh once a file is loaded or undone. */
  refresh: string[]
}) {
  const { t } = useTranslation()
  const kinds = useKinds(props.dashboardKey)
  const [draft, setDraft] = useState<ImportDraft | null>(null)
  const [applied, setApplied] = useState<string | null>(null)
  const opening = useAction([KEY])
  const label = (key: string, options = {}) => t(`imports.${key}`, options)

  function start(next: ImportDraft) {
    setApplied(null)
    setDraft(next)
  }

  return (
    <Stack gap="lg">
      <Stack gap={4}>
        <Title order={3}>{label('title')}</Title>
        <Text size="sm" c="dimmed" maw={820}>
          {label('intro')}
        </Text>
      </Stack>
      {kinds.isLoading && <Loader aria-label={t('app.loading')} />}
      {kinds.isError && <Alert color="red">{errorMessage(kinds.error)}</Alert>}
      {opening.error && <Alert color="red">{opening.error}</Alert>}
      {applied && (
        <Alert color="teal" withCloseButton onClose={() => setApplied(null)}>
          {label('applied', { file: applied })}
        </Alert>
      )}
      {draft ? (
        <DraftPanel
          key={draft.id}
          initial={draft}
          refresh={props.refresh}
          onApplied={() => {
            setApplied(draft.file_name)
            setDraft(null)
          }}
          onDiscarded={() => setDraft(null)}
        />
      ) : (
        <>
          {kinds.data?.length === 0 && <Text c="dimmed">{label('none')}</Text>}
          <SimpleGrid cols={{ base: 1, md: 2 }}>
            {kinds.data?.map((kind) => (
              <KindCard
                key={kind.kind}
                dashboardKey={props.dashboardKey}
                kind={kind}
                onUploaded={start}
              />
            ))}
          </SimpleGrid>
          <ImportHistory
            dashboardKey={props.dashboardKey}
            refresh={props.refresh}
            onResume={(id) =>
              void opening.run(() => openDraft(id)).then((found) => found && start(found))
            }
          />
        </>
      )}
    </Stack>
  )
}
