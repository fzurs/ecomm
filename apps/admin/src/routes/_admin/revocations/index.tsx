import { createFileRoute } from "@tanstack/react-router"
import { AppHeader, AppHeaderNav } from "@/components/app-header"
import { RowActionsProvider } from "@/context/row-actions-provider"
import { RevocationViewDrawer } from "@/features/revocations/components/revocation-view-drawer"
import { RevocationsTable } from "@/features/revocations/components/revocations-table"

export const Route = createFileRoute("/_admin/revocations/")({
  component: RevocationsPage,
})

/** The store's "botón de arrepentimiento" requests (Res. 424/2020). */
function RevocationsPage() {
  return (
    <RowActionsProvider>
      <AppHeader>
        <AppHeaderNav page="Revocations" />
      </AppHeader>
      <main className="@container/main flex flex-1 flex-col gap-6 px-4 py-6 lg:px-6">
        <RevocationsTable />
        <RevocationViewDrawer />
      </main>
    </RowActionsProvider>
  )
}
