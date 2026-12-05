import type { QueryClient } from "@tanstack/react-query"
import { createRootRouteWithContext, Outlet } from "@tanstack/react-router"
import { Toaster } from "@workspace/ui/components/sonner"
import { ThemeProvider } from "@workspace/ui/components/theme-provider"
import { NuqsAdapter } from "nuqs/adapters/tanstack-router"
import { ReactQueryProvider } from "@/components/react-query-provider"
import { NotFound } from "@/components/route-error"

export const Route = createRootRouteWithContext<{ queryClient: QueryClient }>()(
  {
    component: RootLayout,
    notFoundComponent: NotFound,
  }
)

function RootLayout() {
  return (
    <ThemeProvider>
      <NuqsAdapter>
        <ReactQueryProvider>
          <Outlet />
        </ReactQueryProvider>
      </NuqsAdapter>
      <Toaster richColors />
    </ThemeProvider>
  )
}
