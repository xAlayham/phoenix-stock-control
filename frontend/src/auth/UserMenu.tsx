import { ActionIcon, Button, Menu } from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { IconChevronDown, IconKey, IconLogout, IconUser } from '@tabler/icons-react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { logOut } from '../api/auth'
import { errorMessage } from '../api/errors'
import { ChangePasswordModal } from './ChangePasswordModal'
import { ME_KEY, useMe } from './useMe'

/** compact: just an icon (on phones), still named after the user for screen readers. */
export function UserMenu({ compact = false }: { compact?: boolean }) {
  const { t } = useTranslation()
  const { data: me } = useMe()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [changing, setChanging] = useState(false)

  const logout = useMutation({
    mutationFn: logOut,
    onSuccess: () => {
      // Forget everything this user saw, so the next person can't see it.
      queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== ME_KEY[0] })
      queryClient.setQueryData(ME_KEY, null)
      void navigate('/login', { replace: true })
    },
    onError: (error) => notifications.show({ color: 'red', message: errorMessage(t, error) }),
  })

  if (!me) return null
  return (
    <>
      <Menu position="bottom-end">
        <Menu.Target>
          {compact ? (
            <ActionIcon variant="subtle" color="gray" size="lg" aria-label={me.display_name}>
              <IconUser size={20} />
            </ActionIcon>
          ) : (
            <Button
              variant="subtle"
              color="gray"
              size="compact-sm"
              leftSection={<IconUser size={16} />}
              rightSection={<IconChevronDown size={14} />}
            >
              {me.display_name}
            </Button>
          )}
        </Menu.Target>
        <Menu.Dropdown>
          {compact && <Menu.Label>{me.display_name}</Menu.Label>}
          <Menu.Item leftSection={<IconKey size={16} />} onClick={() => setChanging(true)}>
            {t('password.title')}
          </Menu.Item>
          <Menu.Item leftSection={<IconLogout size={16} />} onClick={() => logout.mutate()}>
            {t('login.logOut')}
          </Menu.Item>
        </Menu.Dropdown>
      </Menu>
      {changing && <ChangePasswordModal onClose={() => setChanging(false)} />}
    </>
  )
}
