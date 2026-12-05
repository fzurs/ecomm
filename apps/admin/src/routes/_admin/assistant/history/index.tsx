import { createFileRoute, useNavigate } from "@tanstack/react-router"
import { AppHeader, AppHeaderNav } from "@/components/app-header"
import { AssistantConversations } from "@/components/assistant/assistant-conversations"

export const Route = createFileRoute("/_admin/assistant/history/")({
  component: AssistantHistoryPage,
})

// A static segment: it takes precedence over [id].
function AssistantHistoryPage() {
  const navigate = useNavigate()

  return (
    <>
      <AppHeader>
        <AppHeaderNav
          parents={[{ label: "Assistant", to: "/assistant" }]}
          page="History"
        />
      </AppHeader>
      <main className="@container/main flex flex-1 flex-col gap-6 px-4 py-6 lg:px-6">
        <AssistantConversations
          // A bit wider than the chat's column (max-w-2xl).
          className="mx-auto w-full max-w-3xl"
          listClassName="p-0"
          selected={null}
          onSelect={(id) =>
            navigate({ to: "/assistant/$id", params: { id: String(id) } })
          }
        />
      </main>
    </>
  )
}
