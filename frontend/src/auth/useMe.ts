import { useQuery } from '@tanstack/react-query'

import { getMe } from '../api/auth'

export const ME_KEY = ['me'] as const

/** The logged-in user (null: logged out). Fetched once, then kept until login or logout. */
export function useMe() {
  return useQuery({ queryKey: ME_KEY, queryFn: getMe, staleTime: Infinity })
}

/**
 * Whether the logged-in user may do something, e.g. can('delivery_notes.cancel').
 * Only hides buttons: the backend checks every request anyway.
 */
export function useCan(): (permission: string) => boolean {
  const { data } = useMe()
  return (permission) => data?.permissions.includes(permission) ?? false
}
