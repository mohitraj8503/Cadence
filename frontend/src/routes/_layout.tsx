import { createFileRoute, Outlet, useRouterState } from "@tanstack/react-router"
import { useEffect } from "react"

import { StitchAppShell } from "@/components/StitchAppShell"
import { useTheme } from "@/components/theme-provider"
import { isLoggedIn } from "@/hooks/useAuth"
import { useProfile } from "@/hooks/useProfile"

export const Route = createFileRoute("/_layout")({
  component: Layout,
  beforeLoad: async () => {
    if (!isLoggedIn()) {
      window.location.replace("/")
    }
  },
})

function Layout() {
  const profileQuery = useProfile()
  const { setTheme } = useTheme()
  const pathname = useRouterState({
    select: (state) => state.location.pathname,
  })
  const isDashboardRoute = pathname === "/dashboard"

  useEffect(() => {
    if (profileQuery.data) setTheme(profileQuery.data.theme)
  }, [profileQuery.data?.theme, setTheme, profileQuery.data])

  if (isDashboardRoute) {
    return (
      <div key={pathname} className="cadence-tab-enter">
        <Outlet />
      </div>
    )
  }

  return (
    <StitchAppShell>
      <div key={pathname} className="cadence-tab-enter">
        <Outlet />
      </div>
    </StitchAppShell>
  )
}
