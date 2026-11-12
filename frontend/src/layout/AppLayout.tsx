import { AppShell, Burger, Group, NavLink, Title } from '@mantine/core'
import { useDisclosure } from '@mantine/hooks'
import { IconHistory, IconPackage, IconTruckDelivery, IconUsers } from '@tabler/icons-react'
import { useTranslation } from 'react-i18next'
import { NavLink as RouterNavLink, Outlet } from 'react-router'

import { UserMenu } from '../auth/UserMenu'
import { useCan } from '../auth/useMe'
import { LanguageSwitch } from './LanguageSwitch'

const NAV = [
  { to: '/items', label: 'nav.items', icon: IconPackage },
  { to: '/delivery-notes', label: 'nav.deliveryNotes', icon: IconTruckDelivery },
  { to: '/customers', label: 'nav.customers', icon: IconUsers },
  { to: '/activity', label: 'nav.activity', icon: IconHistory, permission: 'audit_log.view' },
] as const

export function AppLayout() {
  const { t } = useTranslation()
  const [opened, { toggle, close }] = useDisclosure()
  const can = useCan()
  const nav = NAV.filter((entry) => !('permission' in entry) || can(entry.permission))

  return (
    <AppShell
      header={{ height: 56 }}
      navbar={{ width: 220, breakpoint: 'sm', collapsed: { mobile: !opened } }}
      padding="md"
    >
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between">
          <Group gap="sm">
            <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" />
            <Title order={4}>{t('app.title')}</Title>
          </Group>
          <Group gap="xs">
            <LanguageSwitch />
            <UserMenu />
          </Group>
        </Group>
      </AppShell.Header>

      <AppShell.Navbar p="xs">
        {nav.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            component={RouterNavLink}
            to={to}
            label={t(label)}
            leftSection={<Icon size={18} stroke={1.5} />}
            onClick={close}
          />
        ))}
      </AppShell.Navbar>

      <AppShell.Main>
        <Outlet />
      </AppShell.Main>
    </AppShell>
  )
}
