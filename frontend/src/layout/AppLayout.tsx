import { AppShell, Burger, Divider, Group, NavLink, Title } from '@mantine/core'
import { useDisclosure, useMediaQuery } from '@mantine/hooks'
import { IconHistory, IconPackage, IconTruckDelivery, IconUsers } from '@tabler/icons-react'
import { useTranslation } from 'react-i18next'
import { NavLink as RouterNavLink, Outlet } from 'react-router'

import { UserMenu } from '../auth/UserMenu'
import { useCan } from '../auth/useMe'
import { LanguageSwitch } from './LanguageSwitch'

/** Narrower than Mantine's "sm" breakpoint (48em): phones. */
export const PHONE_QUERY = '(max-width: 47.99em)'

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
  // Read at once, not after the first paint, so a phone never flashes the desktop header.
  const phone = useMediaQuery(PHONE_QUERY, false, { getInitialValueInEffect: false })

  return (
    <AppShell
      header={{ height: 56 }}
      navbar={{ width: 220, breakpoint: 'sm', collapsed: { mobile: !opened } }}
      padding="md"
    >
      <AppShell.Header>
        {/* One line at any width: on phones the language switch moves into the menu
            and the user button shrinks to an icon. */}
        <Group h="100%" px="md" justify="space-between" wrap="nowrap">
          <Group gap="sm" wrap="nowrap" style={{ minWidth: 0 }}>
            <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" aria-label={t('app.menu')} />
            <Title order={4} lineClamp={1}>
              {t('app.title')}
            </Title>
          </Group>
          <Group gap="xs" wrap="nowrap">
            {!phone && <LanguageSwitch />}
            <UserMenu compact={phone} />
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
        {phone && (
          <>
            <Divider my="sm" />
            <LanguageSwitch />
          </>
        )}
      </AppShell.Navbar>

      <AppShell.Main>
        <Outlet />
      </AppShell.Main>
    </AppShell>
  )
}
