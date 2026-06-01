import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import axios from 'axios'

const API_URL = '/api/v1'

interface User {
  id: string
  username: string
  email: string
  full_name: string | null
  avatar_url: string | null
  is_superuser: boolean
}

export const useAuthStore = defineStore('auth', () => {
  const router = useRouter()

  const user = ref<User | null>(null)
  const token = ref<string | null>(localStorage.getItem('token'))
  const refreshToken = ref<string | null>(localStorage.getItem('refreshToken'))

  const isAuthenticated = computed(() => !!token.value)

  // Set auth header
  const setAuthHeader = () => {
    if (token.value) {
      axios.defaults.headers.common['Authorization'] = `Bearer ${token.value}`
    } else {
      delete axios.defaults.headers.common['Authorization']
    }
  }

  // Initialize auth state
  // 个人使用模式：自动以访客身份登录，跳过真实认证
  const initAuth = () => {
    // 如果已有真实登录 token，保留不覆盖
    const existingToken = localStorage.getItem('token')
    if (existingToken && existingToken !== 'guest-token') {
      token.value = existingToken
      setAuthHeader()
      return
    }

    token.value = 'guest-token'
    user.value = {
      id: 'guest-user',
      username: 'guest',
      email: 'guest@example.com',
      full_name: 'Guest',
      avatar_url: null,
      is_superuser: false,
    }
    localStorage.setItem('token', token.value)
    setAuthHeader()
  }

  // Login
  const login = async (username: string, password: string) => {
    const formData = new URLSearchParams()
    formData.append('username', username)
    formData.append('password', password)

    const response = await axios.post(`${API_URL}/auth/login`, formData, {
      headers: {
        'Content-Type': 'application/x-www-form-urlencoded',
      },
    })

    const { access_token, refresh_token, user: userData } = response.data

    token.value = access_token
    refreshToken.value = refresh_token
    user.value = userData

    localStorage.setItem('token', access_token)
    localStorage.setItem('refreshToken', refresh_token)

    setAuthHeader()
    router.push('/')
  }

  // Register
  const register = async (data: {
    username: string
    email: string
    password: string
    full_name?: string
  }) => {
    await axios.post(`${API_URL}/auth/register`, data)
    await login(data.username, data.password)
  }

  // Logout
  const logout = async () => {
    try {
      // Flush conversation buffers to DB before logging out
      await axios.post(`${API_URL}/auth/logout`)
    } catch (error) {
      // Ignore errors, proceed with logout anyway
    }

    user.value = null
    token.value = null
    refreshToken.value = null

    localStorage.removeItem('token')
    localStorage.removeItem('refreshToken')

    setAuthHeader()
    router.push('/login')
  }

  // Fetch user
  const fetchUser = async () => {
    try {
      const response = await axios.get(`${API_URL}/auth/me`)
      user.value = response.data
    } catch (error) {
      logout()
    }
  }

  return {
    user,
    token,
    isAuthenticated,
    login,
    register,
    logout,
    initAuth,
  }
})
