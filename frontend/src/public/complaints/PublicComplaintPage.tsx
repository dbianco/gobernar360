import {
  Alert,
  Anchor,
  Button,
  NativeSelect,
  Stack,
  Text,
  Textarea,
  TextInput,
  Title,
  VisuallyHidden,
} from '@mantine/core'
import { useQueryClient } from '@tanstack/react-query'
import { type FormEvent, type ReactNode, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router-dom'

import { ApiError } from '../../api/client'
import { errorMessage } from '../../platform/errorMessage'
import type { Position } from '../../platform/geo/types'
import {
  type ComplaintFormInfo,
  sendComplaint,
  sendPhoto,
  sendVerifiedComplaint,
  type Submitted,
  trackingPath,
  useComplaintForm,
} from './api'
import { Frame } from '../Frame'
import { PhotoPicker } from './PhotoPicker'
import { PlaceField } from './PlaceField'
import { residentKey, useResidentDoor, useResidentSession } from '../residentDoor'
import { Sent } from './Sent'
import { shrinkPhoto } from '../../platform/shrinkPhoto'
import { SignedAs } from './SignedAs'

const NOTHING = {
  type_id: '',
  address: '',
  description: '',
  contact_name: '',
  contact_email: '',
  contact_phone: '',
  website: '',
}

function Part(props: { title: string; hint?: string; children: ReactNode }) {
  return (
    <Stack gap="sm" component="section" aria-label={props.title}>
      <div>
        <Title order={2} fz="h3">
          {props.title}
        </Title>
        {props.hint && (
          <Text size="sm" c="dimmed">
            {props.hint}
          </Text>
        )}
      </div>
      {props.children}
    </Stack>
  )
}

function ComplaintForm({ form }: { form: ComplaintFormInfo }) {
  const { t } = useTranslation()
  const label = (key: string, options = {}) => t(`public.complaints.${key}`, options)
  const [values, setValues] = useState(NOTHING)
  const queryClient = useQueryClient()
  const door = useResidentDoor(form.slug)
  const session = useResidentSession(form.slug, door.isSuccess).data ?? null
  const [withName, setWithName] = useState(true)
  const signed = withName && Boolean(session?.full_name)
  const [position, setPosition] = useState<Position | null>(null)
  const [photos, setPhotos] = useState<File[]>([])
  const [error, setError] = useState<string | null>(null)
  // What is being done, to say so: on a phone it may take a while.
  const [progress, setProgress] = useState<string | null>(null)
  const [sent, setSent] = useState<Submitted | null>(null)
  const field = (name: keyof typeof values) => ({
    name,
    value: values[name],
    onChange: (event: { currentTarget: { value: string } }) => {
      const value = event.currentTarget.value
      setValues((current) => ({ ...current, [name]: value }))
    },
  })

  /** One by one, and each that fails stays to be tried again. */
  async function sendPhotos(code: string, files: File[]) {
    const missing: File[] = []
    for (const [index, file] of files.entries()) {
      setProgress(label('sendingPhoto', { number: index + 1, total: files.length }))
      try {
        await sendPhoto(form.slug, code, await shrinkPhoto(file))
      } catch {
        missing.push(file)
      }
    }
    setPhotos(missing)
    setProgress(null)
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError(null)
    setProgress(label('sending'))
    try {
      const { contact_name, ...rest } = values
      const body = {
        ...rest,
        contact_email: values.contact_email.trim() || null,
        location: position && { type: 'Point' as const, coordinates: position },
      }
      const received = signed
        ? await sendVerifiedComplaint(form.slug, body)
        : await sendComplaint(form.slug, { ...body, contact_name })
      await sendPhotos(received.code, photos)
      setSent(received)
    } catch (caught) {
      const ended = signed && caught instanceof ApiError && caught.status === 401
      // What was written stays; they choose between signing in again and not giving their name.
      if (ended) queryClient.setQueryData(residentKey(form.slug), null)
      setError(ended ? label('cidi.ended') : errorMessage(caught))
      setProgress(null)
    }
  }

  if (sent) {
    return (
      <Sent
        form={form}
        sent={sent}
        missing={photos.length}
        retrying={progress !== null}
        onRetry={() => void sendPhotos(sent.code, photos)}
        onAnother={() => {
          // Whoever sends another is the same person, in another place.
          setValues({ ...values, type_id: '', address: '', description: '' })
          setPosition(null)
          setPhotos([])
          setSent(null)
          window.scrollTo(0, 0)
        }}
      />
    )
  }

  return (
    <form onSubmit={submit}>
      <Stack gap="xl">
        <Stack gap="xs">
          <Text>{label('intro', { name: form.name })}</Text>
          <Text size="sm" c="dimmed">
            {label('emergency')}
          </Text>
          {form.notice && (
            <Alert color="blue">
              <Text size="sm" style={{ whiteSpace: 'pre-wrap' }}>
                {form.notice}
              </Text>
            </Alert>
          )}
          <SignedAs
            slug={form.slug}
            session={session}
            withName={withName}
            onChange={setWithName}
          />
        </Stack>

        <Part title={label('what')}>
          <NativeSelect
            label={label('type')}
            required
            withAsterisk={false}
            {...field('type_id')}
            data={[
              { value: '', label: label('chooseType'), disabled: true },
              ...form.types.map((type) => ({ value: type.id, label: type.name })),
            ]}
          />
          <Textarea
            label={label('description')}
            description={label('descriptionHint')}
            autosize
            minRows={3}
            maxLength={2000}
            {...field('description')}
          />
          <PhotoPicker files={photos} max={form.max_photos} onChange={setPhotos} />
        </Part>

        <Part title={label('where')}>
          <TextInput
            label={label('address')}
            description={label('addressHint')}
            required
            withAsterisk={false}
            maxLength={200}
            {...field('address')}
          />
          <PlaceField form={form} position={position} onChange={setPosition} />
        </Part>

        <Part title={label('contact')} hint={label('contactHint', { count: form.contact_days })}>
          {signed ? (
            <TextInput
              label={label('cidi.name')}
              description={label('cidi.nameHint')}
              value={session!.full_name}
              readOnly
              variant="filled"
            />
          ) : (
            <TextInput
              label={label('contactName')}
              autoComplete="name"
              maxLength={200}
              {...field('contact_name')}
            />
          )}
          <TextInput
            label={label('contactEmail')}
            type="email"
            autoComplete="email"
            maxLength={320}
            {...field('contact_email')}
          />
          <TextInput
            label={label('contactPhone')}
            type="tel"
            autoComplete="tel"
            pattern="[0-9+\-(). ]*"
            title={label('contactPhoneHint')}
            maxLength={50}
            {...field('contact_phone')}
          />
          <VisuallyHidden aria-hidden>
            <input type="text" tabIndex={-1} autoComplete="off" {...field('website')} />
          </VisuallyHidden>
        </Part>

        <Stack gap="xs">
          {error && (
            <Alert color="red" role="alert">
              {error}
            </Alert>
          )}
          <Button type="submit" size="md" fullWidth loading={progress !== null}>
            {label('submit')}
          </Button>
          <Text size="sm" c="dimmed" role="status">
            {progress}
          </Text>
          <ToTracking slug={form.slug} />
        </Stack>
      </Stack>
    </form>
  )
}

/** For whoever comes back to see how it is going. */
function ToTracking({ slug }: { slug: string }) {
  const { t } = useTranslation()
  return (
    <Anchor component={Link} to={trackingPath(slug)}>
      {t('public.complaints.haveCode')}
    </Anchor>
  )
}

/** Anybody reports a problem to the municipality, without an account. */
export default function PublicComplaintPage() {
  const { t } = useTranslation()
  const { slug = '' } = useParams()
  const form = useComplaintForm(slug)
  return (
    <Frame form={form} title={t('public.complaints.title')}>
      {(info) =>
        info.is_open ? (
          <ComplaintForm form={info} />
        ) : (
          <>
            <Alert color="gray">{t('public.complaints.closed', { name: info.name })}</Alert>
            <ToTracking slug={slug} />
          </>
        )
      }
    </Frame>
  )
}
