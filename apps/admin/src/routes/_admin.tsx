import { createFileRoute, Outlet } from "@tanstack/react-router"
import { SidebarInset, SidebarProvider } from "@workspace/ui/components/sidebar"
import type * as React from "react"
import { AppSidebar } from "@/components/app-sidebar"
import { AssistantProvider } from "@/components/assistant/assistant-provider"
import { AuthGuard } from "@/components/auth-guard"

/** Every page but /login: a staff session (AuthGuard), the sidebar and the assistant. */
export const Route = createFileRoute("/_admin")({
  component: AdminLayout,
})

function AdminLayout() {
  return (
    <AuthGuard>
      <SidebarProvider
        className="[&_[data-slot=sidebar-container]]:duration-100 [&_[data-slot=sidebar-gap]]:duration-100"
        style={
          {
            "--sidebar-width": "calc(var(--spacing) * 72)",
          } as React.CSSProperties
        }
      >
        <AssistantProvider>
          <AppSidebar />
          {/* min-w-0: without it a long header title widens the whole page
              instead of truncating. */}
          <SidebarInset className="min-w-0">
            <Outlet />
          </SidebarInset>
        </AssistantProvider>
      </SidebarProvider>
    </AuthGuard>
  )
}
