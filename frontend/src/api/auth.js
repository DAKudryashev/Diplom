import { api, clearTokens, setTokens } from './client'

export async function login(username, password) {
  const { data } = await api.post('/auth/login', { username, password })
  setTokens(data)
  return data
}

export async function logout() {
  const refreshToken = localStorage.getItem('refresh_token')
  try {
    if (refreshToken) {
      await api.post('/auth/logout', { refresh_token: refreshToken })
    }
  } finally {
    clearTokens()
  }
}
