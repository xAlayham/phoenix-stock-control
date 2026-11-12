import { Alert, Button, Center, Loader } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Navigate, useLocation } from 'react-router'

import { errorMessage } from '../api/errors'
import { AppLayout } from '../layout/AppLayout'
import { useMe } from './useMe'

/** The app for logged-in users; anyone else is sent to the login page, and back after. */
export function RequireLogin() {
  const { t } = useTranslation()
  const location = useLocation()
  const me = useMe()

  if (me.isPending) {
    return (
      <Center h="100vh">
        <Loader />
      </Center>
    )
  }
  if (me.isError) {
    return (
      <Center h="100vh" p="md">
        <Alert color="red" title={errorMessage(t, me.error)}>
          <Button variant="light" color="red" size="xs" onClick={() => void me.refetch()}>
            {t('common.retry')}
          </Button>
        </Alert>
      </Center>
    )
  }
  if (me.data === null) {
    return <Navigate to="/login" replace state={{ from: location }} />
  }
  return <AppLayout />
}
