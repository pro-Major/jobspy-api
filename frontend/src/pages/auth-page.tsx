import { useState, type FormEvent } from "react"
import { Navigate } from "react-router-dom"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { useAuth } from "@/hooks/use-auth"

export function AuthPage() {
  const { user, login, register } = useAuth()
  const [mode, setMode] = useState<"login" | "register">("login")
  const [error, setError] = useState("")
  const [pending, setPending] = useState(false)

  if (user) {
    return <Navigate to="/" replace />
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setPending(true)
    setError("")
    try {
      const email = String(form.get("email") || "")
      const password = String(form.get("password") || "")
      if (mode === "login") {
        await login(email, password)
      } else {
        await register(email, password, String(form.get("full_name") || ""))
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed")
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-6">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle>Job Search</CardTitle>
          <CardDescription>Register or log in with email and password.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          <div className="grid grid-cols-2 gap-2">
            <Button type="button" variant={mode === "login" ? "default" : "outline"} onClick={() => setMode("login")}>
              Log in
            </Button>
            <Button type="button" variant={mode === "register" ? "default" : "outline"} onClick={() => setMode("register")}>
              Register
            </Button>
          </div>
          {error ? <p className="text-sm text-destructive">{error}</p> : null}
          <form className="space-y-4" onSubmit={onSubmit}>
            {mode === "register" ? (
              <div className="space-y-2">
                <Label htmlFor="full_name">Full name</Label>
                <Input id="full_name" name="full_name" />
              </div>
            ) : null}
            <div className="space-y-2">
              <Label htmlFor="email">Email</Label>
              <Input id="email" name="email" type="email" required />
            </div>
            <div className="space-y-2">
              <Label htmlFor="password">Password</Label>
              <Input id="password" name="password" type="password" minLength={8} required />
            </div>
            <Button type="submit" className="w-full" disabled={pending}>
              {pending ? "Please wait..." : mode === "login" ? "Log in" : "Create account"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  )
}
