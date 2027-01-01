import { Briefcase, ClipboardList, LayoutDashboard, LogOut, UserRound } from "lucide-react"
import { NavLink, Outlet, useNavigate } from "react-router-dom"

import { Button } from "@/components/ui/button"
import { useAuth } from "@/hooks/use-auth"
import { cn } from "@/lib/utils"

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/jobs", label: "Jobs", icon: Briefcase, end: false },
  { to: "/applications", label: "Applications", icon: ClipboardList, end: false },
  { to: "/profile", label: "Profile", icon: UserRound, end: false },
]

export function AppShell() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  return (
    <div className="min-h-screen bg-background md:grid md:grid-cols-[240px_1fr]">
      <aside className="border-b md:border-r md:border-b-0">
        <div className="flex h-full flex-col gap-6 p-6">
          <div>
            <p className="text-lg font-semibold tracking-tight">Job Search</p>
            <p className="text-sm text-muted-foreground">Application workspace</p>
          </div>
          <nav className="flex flex-wrap gap-2 md:flex-col">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) =>
                    cn(
                      "inline-flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium",
                      isActive ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:bg-accent hover:text-accent-foreground"
                    )
                  }
                >
                  <Icon className="size-4" />
                  {item.label}
                </NavLink>
              )
            })}
          </nav>
          <div className="mt-auto space-y-3">
            <p className="truncate text-sm text-muted-foreground">{user?.email}</p>
            <Button
              variant="outline"
              className="w-full"
              onClick={async () => {
                await logout()
                navigate("/login")
              }}
            >
              <LogOut className="size-4" />
              Log out
            </Button>
          </div>
        </div>
      </aside>
      <main className="min-w-0 p-6 md:p-8">
        <Outlet />
      </main>
    </div>
  )
}
