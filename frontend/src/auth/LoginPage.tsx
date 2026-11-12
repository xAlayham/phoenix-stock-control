import {
  Alert,
  Button,
  Center,
  Group,
  Paper,
  PasswordInput,
  Stack,
  TextInput,
  Title,
} from '@mantine/core'
import { useForm } from '@mantine/form'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Navigate, type Location, useLocation, useNavigate } from 'react-router'

import { logIn } from '../api/auth'
import { ApiError } from '../api/client'
import { errorMessage } from '../api/errors'
import { LanguageSwitch } from '../layout/LanguageSwitch'
import { ME_KEY, useMe } from './useMe'

export function LoginPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const location = useLocation()
  const queryClient = useQueryClient()
  const me = useMe()
  // Where the user was going before being sent here.
  const from = (location.state as { from?: Location } | null)?.from
  const next = from ? `${from.pathname}${from.search}` : '/'

  const form = useForm({
    initialValues: { username: '', password: '' },
    validate: {
      username: (value) => (value.trim() ? null : t('validation.required')),
      password: (value) => (value ? null : t('validation.required')),
    },
  })

  const login = useMutation({
    mutationFn: (values: typeof form.values) => logIn(values.username, values.password),
    onSuccess: (user) => {
      // Nothing cached from an earlier user may show up for this one.
      queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== ME_KEY[0] })
      queryClient.setQueryData(ME_KEY, user)
      void navigate(next, { replace: true })
    },
    onError: () => form.setFieldValue('password', ''),
  })

  if (me.data) return <Navigate to={next} replace />

  return (
    <Center mih="100vh" p="md">
      <Paper withBorder p="lg" w="100%" maw={380}>
        <form onSubmit={form.onSubmit((values) => login.mutate(values))} noValidate>
          <Stack>
            <Group justify="space-between">
              <Title order={3}>{t('login.title')}</Title>
              <LanguageSwitch />
            </Group>
            {login.isError && (
              <Alert color="red" title={loginError(t, login.error)} />
            )}
            <TextInput
              label={t('login.username')}
              autoComplete="username"
              autoCapitalize="none"
              data-autofocus
              {...form.getInputProps('username')}
            />
            <PasswordInput
              label={t('login.password')}
              autoComplete="current-password"
              {...form.getInputProps('password')}
            />
            <Button type="submit" loading={login.isPending}>
              {t('login.submit')}
            </Button>
          </Stack>
        </form>
      </Paper>
    </Center>
  )
}

function loginError(t: ReturnType<typeof useTranslation>['t'], error: unknown): string {
  if (error instanceof ApiError && error.code === 'too_many_attempts') {
    const seconds = (error.details as { retry_after_seconds: number }).retry_after_seconds
    return t('login.tooManyAttempts', { count: Math.ceil(seconds / 60) })
  }
  return errorMessage(t, error)
}
