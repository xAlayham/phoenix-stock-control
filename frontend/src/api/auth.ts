import { ApiError, api } from './client'

export interface CurrentUser {
  id: number
  username: string
  display_name: string
  role: string
  permissions: string[]
}

/** Who is logged in, or null if nobody is (the session cookie is missing or expired). */
export async function getMe(): Promise<CurrentUser | null> {
  try {
    return await api<CurrentUser>('/auth/me')
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null
    throw error
  }
}

/** The backend answers with a session cookie the browser keeps; JavaScript never sees it. */
export const logIn = (username: string, password: string) =>
  api<CurrentUser>('/auth/login', { method: 'POST', body: { username, password } })

export const logOut = () => api<void>('/auth/logout', { method: 'POST' })

/** Logs you out on every other device; this browser stays logged in. */
export const changePassword = (currentPassword: string, newPassword: string) =>
  api<void>('/auth/password', {
    method: 'POST',
    body: { current_password: currentPassword, new_password: newPassword },
  })
