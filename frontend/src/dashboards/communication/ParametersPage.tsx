import { Alert, Button, Group, Loader, NativeSelect, Stack, Switch, Table, Text, TextInput, Title } from '@mantine/core'
import { IconTrash } from '@tabler/icons-react'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { errorMessage } from '../../platform/errorMessage'
import { HelpTh } from '../../platform/HelpTh'
import { IndicatorTargets } from '../../platform/indicators/IndicatorTargets'
import { useConfirm } from '../../platform/confirmContext'
import { KEY, send, useAccounts, useAction } from './api'
import { ACCOUNT_KINDS, type Account, type AccountBody, type AccountKind, NETWORKS, type Network } from './types'

const body = (account: Account, changes: Partial<AccountBody> = {}): AccountBody => ({
  network: account.network,
  kind: account.kind,
  label: account.label,
  active: account.active,
  ...changes,
})

function AddAccount({ onAdd, pending }: { onAdd: (body: AccountBody) => Promise<unknown>; pending: boolean }) {
  const { t } = useTranslation()
  const [label, setLabel] = useState('')
  const [network, setNetwork] = useState<Network>('instagram')
  const [kind, setKind] = useState<AccountKind>('municipality')

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!label.trim()) return
    if (await onAdd({ label: label.trim(), network, kind, active: true })) setLabel('')
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Group align="flex-end">
        <TextInput
          label={t('communication.parameters.label')}
          description={t('communication.parameters.labelHint')}
          maxLength={100}
          value={label}
          onChange={(event) => setLabel(event.currentTarget.value)}
        />
        <NativeSelect
          label={t('communication.parameters.network')}
          data={NETWORKS.map((value) => ({ value, label: t(`communication.networks.${value}`) }))}
          value={network}
          onChange={(event) => setNetwork(event.currentTarget.value as Network)}
        />
        <NativeSelect
          label={t('communication.parameters.kind')}
          data={ACCOUNT_KINDS.map((value) => ({ value, label: t(`communication.kinds.${value}`) }))}
          value={kind}
          onChange={(event) => setKind(event.currentTarget.value as AccountKind)}
        />
        <Button type="submit" loading={pending} disabled={!label.trim()}>
          {t('communication.parameters.add')}
        </Button>
      </Group>
    </form>
  )
}

function AccountsTable({ accounts }: { accounts: Account[] }) {
  const { t } = useTranslation()
  const action = useAction()
  const confirm = useConfirm()
  const help = (key: string) => t(`communication.help.accounts.${key}`)
  const path = (account: Account) => `/accounts/${account.id}`

  async function remove(account: Account) {
    if (await confirm({
        title: t('communication.parameters.deleteTitle'),
        message: t('communication.parameters.deleteMessage', { name: account.label }),
        confirmLabel: t('app.delete'),
        danger: true,
      })) {
      await action.run(() => send('DELETE', path(account)))
    }
  }

  return (
    <Stack>
      {action.error && <Alert color="red">{action.error}</Alert>}
      <AddAccount
        pending={action.pending}
        onAdd={(account) => action.run(() => send('POST', '/accounts', account))}
      />
      {accounts.length === 0 && <Text c="dimmed">{t('communication.parameters.none')}</Text>}
      {accounts.length > 0 && (
        <Table.ScrollContainer minWidth={520}>
          <Table aria-label={t('communication.parameters.accounts')}>
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={help('label')}>{t('communication.parameters.label')}</HelpTh>
                <HelpTh help={help('network')}>{t('communication.parameters.network')}</HelpTh>
                <HelpTh help={help('kind')}>{t('communication.parameters.kind')}</HelpTh>
                <HelpTh help={help('active')}>{t('communication.parameters.active')}</HelpTh>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {accounts.map((account) => (
                <Table.Tr key={account.id}>
                  <Table.Td>{account.label}</Table.Td>
                  <Table.Td>{t(`communication.networks.${account.network}`)}</Table.Td>
                  <Table.Td>{t(`communication.kinds.${account.kind}`)}</Table.Td>
                  <Table.Td>
                    <Switch
                      aria-label={t('communication.parameters.activeOf', { name: account.label })}
                      checked={account.active}
                      onChange={(event) => {
                        const active = event.currentTarget.checked
                        void action.run(() => send('PUT', path(account), body(account, { active })))
                      }}
                    />
                  </Table.Td>
                  <Table.Td ta="right">
                    <Button
                      variant="subtle"
                      color="red"
                      size="compact-sm"
                      leftSection={<IconTrash size={14} aria-hidden />}
                      disabled={(account.uses ?? 0) > 0}
                      title={(account.uses ?? 0) > 0 ? t('communication.parameters.inUse') : undefined}
                      onClick={() => void remove(account)}
                    >
                      {t('app.delete')}
                    </Button>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
    </Stack>
  )
}

/** The accounts whose posts are followed, and the targets. */
export function ParametersPage() {
  const { t } = useTranslation()
  const accounts = useAccounts()
  return (
    <Stack>
      <Title order={3}>{t('communication.parameters.accounts')}</Title>
      <Text size="sm" c="dimmed">
        {t('communication.parameters.accountsHint')}
      </Text>
      {accounts.isLoading && <Loader aria-label={t('app.loading')} />}
      {accounts.isError && <Alert color="red">{errorMessage(accounts.error)}</Alert>}
      {accounts.data && <AccountsTable accounts={accounts.data} />}
      <IndicatorTargets dashboardKey={KEY} />
    </Stack>
  )
}
