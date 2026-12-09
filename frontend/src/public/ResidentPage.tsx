import { Alert, Button, Loader, Stack, Text } from '@mantine/core'
import { useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Link, useParams, useSearchParams } from 'react-router-dom'

import { api } from '../api/client'
import { errorMessage } from '../platform/errorMessage'
import { useAction } from '../platform/useAction'
import { Frame } from './Frame'
import { formPath, useComplaintForm } from './complaints/api'
import {
  residentKey,
  type ResidentSession,
  signInPath,
  useResidentDoor,
  useResidentSession,
} from './residentDoor'

const ERRORS = ['cancelled', 'failed']

/** A resident who signed in with CiDi: how sure CiDi is of who they are. */
function SignedIn({ session, onLeave }: { session: ResidentSession; onLeave: () => void }) {
  const { t } = useTranslation()
  const action = useAction([])
  const label = (key: string, options = {}) => t(`public.cidi.${key}`, options)
  const verified = session.level >= 2
  const complaints = useComplaintForm(session.slug)
  return (
    <Stack>
      {action.error && <Alert color="red">{action.error}</Alert>}
      <Alert color={verified ? 'green' : 'yellow'}>
        <Text fw={600}>
          {session.full_name ? label('signedInAs', { name: session.full_name }) : label('signedIn')}
        </Text>
        <Text>{label(verified ? 'verified' : 'confirmed', { level: session.level })}</Text>
        {!verified && <Text mt="xs">{label('howToVerify')}</Text>}
      </Alert>
      <Text size="sm" c="dimmed">
        {label('kept')}
      </Text>
      {complaints.data?.is_open && (
        <Button component={Link} to={formPath(session.slug)}>
          {label(session.full_name ? 'complainAsMe' : 'complain')}
        </Button>
      )}
      <Button
        variant="default"
        loading={action.pending}
        onClick={() =>
          void action.run(async () => {
            await api(`/resident/${session.slug}/session`, { method: 'DELETE' })
            onLeave()
          })
        }
      >
        {label('signOut')}
      </Button>
    </Stack>
  )
}

/** Where residents sign in with their CiDi account at a municipality's public page. */
export default function ResidentPage() {
  const { t } = useTranslation()
  const { slug = '' } = useParams()
  const [params] = useSearchParams()
  const queryClient = useQueryClient()
  const label = (key: string, options = {}) => t(`public.cidi.${key}`, options)
  const door = useResidentDoor(slug)
  const session = useResidentSession(slug, door.isSuccess)
  const code = params.get('error')

  return (
    <Frame form={door} title={label('title')}>
      {() => (
        <>
          {session.isLoading && <Loader aria-label={t('app.loading')} />}
          {session.isError && <Alert color="red">{errorMessage(session.error)}</Alert>}
          {session.data && (
            <SignedIn
              session={session.data}
              onLeave={() => queryClient.setQueryData(residentKey(slug), null)}
            />
          )}
          {session.data === null && (
            <Stack>
              {code && (
                <Alert color="red">
                  {label(`errors.${ERRORS.includes(code) ? code : 'failed'}`)}
                </Alert>
              )}
              <Text>{label('intro')}</Text>
              <Button component="a" href={signInPath(slug)} size="md">
                {label('signIn')}
              </Button>
              <Text size="sm" c="dimmed">
                {label('kept')}
              </Text>
            </Stack>
          )}
        </>
      )}
    </Frame>
  )
}
