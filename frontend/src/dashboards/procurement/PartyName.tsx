import { Anchor, Group, Text } from '@mantine/core'
import { IconLock } from '@tabler/icons-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { formatTaxId } from './format'
import type { Party } from './types'

/**
 * Who sells or offers. A company is named to everybody here; a person, only to whoever may open
 * the registry they are in. Anyone else reads that it was a person, and nothing more.
 */
export function PartyName({ party, withTaxId = false }: { party: Party; withTaxId?: boolean }) {
  const { t } = useTranslation()
  if (party.access !== 'visible') {
    return (
      <Group gap={4} wrap="nowrap" c="dimmed" component="span" display="inline-flex">
        {party.access === 'restricted' && (
          <IconLock size={14} aria-hidden style={{ flexShrink: 0 }} />
        )}
        <Text size="sm" fs="italic" component="span">
          {t(`procurement.party.${party.access}`)}
        </Text>
      </Group>
    )
  }
  return (
    <span>
      {party.path ? (
        <Anchor component={Link} to={party.path} size="sm">
          {party.name}
        </Anchor>
      ) : (
        party.name
      )}
      {withTaxId && party.tax_id && (
        <Text size="xs" c="dimmed" component="span" display="block">
          {t('procurement.party.taxId', { number: formatTaxId(party.tax_id) })}
        </Text>
      )}
    </span>
  )
}

/** Several, one after another: the awards of a purchase may be of different suppliers. */
export function PartyNames({ parties }: { parties: Party[] }) {
  const { t } = useTranslation()
  if (parties.length === 0) return <>{t('app.none')}</>
  return (
    <>
      {parties.map((party, index) => (
        <div key={party.ref ?? index}>
          <PartyName party={party} />
        </div>
      ))}
    </>
  )
}
