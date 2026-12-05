import { createFileRoute } from "@tanstack/react-router"
import { AppHeader, AppHeaderNav } from "@/components/app-header"

export const Route = createFileRoute("/_admin/")({
  component: Page,
})

function Page() {
  return (
    <>
      <AppHeader>
        <AppHeaderNav page="Home" />
      </AppHeader>
    </>
  )
}
