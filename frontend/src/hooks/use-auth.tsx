import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { api, clearToken, getToken, setToken } from "@/lib/api"
import type { AuthResponse, MeResponse, Profile, Resume, User } from "@/lib/types"

type AuthContextValue = {
  token: string
  user: User | null
  profile: Profile | null
  resume: Resume | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string, fullName?: string) => Promise<void>
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [token, setTokenState] = useState(getToken)

  const meQuery = useQuery({
    queryKey: ["auth", "me"],
    enabled: Boolean(token),
    queryFn: () => api<MeResponse>("/api/v1/auth/me"),
    retry: false,
  })

  const loginMutation = useMutation({
    mutationFn: (payload: { email: string; password: string }) =>
      api<AuthResponse>("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
  })

  const registerMutation = useMutation({
    mutationFn: (payload: { email: string; password: string; full_name?: string }) =>
      api<AuthResponse>("/api/v1/auth/register", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
  })

  useEffect(() => {
    if (token && meQuery.isError) {
      clearToken()
      setTokenState("")
      queryClient.clear()
    }
  }, [meQuery.isError, queryClient, token])

  const value = useMemo<AuthContextValue>(() => {
    const persist = async (data: AuthResponse) => {
      setToken(data.token)
      setTokenState(data.token)
      await queryClient.invalidateQueries({ queryKey: ["auth", "me"] })
    }

    return {
      token,
      user: meQuery.data?.user ?? null,
      profile: meQuery.data?.profile ?? null,
      resume: meQuery.data?.resume ?? null,
      loading: Boolean(token) && meQuery.isLoading,
      login: async (email, password) => {
        const data = await loginMutation.mutateAsync({ email, password })
        await persist(data)
      },
      register: async (email, password, fullName) => {
        const data = await registerMutation.mutateAsync({
          email,
          password,
          full_name: fullName || undefined,
        })
        await persist(data)
      },
      logout: async () => {
        try {
          if (getToken()) {
            await api("/api/v1/auth/logout", { method: "POST" })
          }
        } catch {
          // Local session should still clear if the API call fails.
        }
        clearToken()
        setTokenState("")
        queryClient.clear()
      },
    }
  }, [loginMutation, meQuery.data, meQuery.isLoading, queryClient, registerMutation, token])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) {
    throw new Error("useAuth must be used within AuthProvider")
  }
  return context
}
