import { Alert, Anchor, Checkbox, Text } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { type ResidentSession, signInPath, useResidentDoor } from '../residentDoor'

/**
 * Over the form, before anything is typed: what signing in with CiDi is for, or who is signed in and
 * whether the complaint goes with their name. It is never needed.
 */
export function SignedAs(props: {
  slug: string
  session: ResidentSession | null
  withName: boolean
  onChange: (withName: boolean) => void
}) {
  const { t } = useTranslation()
  const door = useResidentDoor(props.slug)
  const { session } = props
  const label = (key: string, options = {}) => t(`public.complaints.cidi.${key}`, options)
  if (!door.data) return null
  if (session?.full_name) {
    return (
      <Alert color="green">
        <Checkbox
          label={label('withName', { name: session.full_name })}
          description={label('withNameHint')}
          checked={props.withName}
          onChange={(event) => props.onChange(event.currentTarget.checked)}
        />
      </Alert>
    )
  }
  return (
    <Text size="sm">
      {session ? (
        label('notVerified')
      ) : (
        <>
          {label('offer')}{' '}
          {/* A full page load: the browser leaves for CiDi. */}
          <Anchor href={signInPath(props.slug, 'complaints')}>{label('signIn')}</Anchor>
        </>
      )}
    </Text>
  )
}
