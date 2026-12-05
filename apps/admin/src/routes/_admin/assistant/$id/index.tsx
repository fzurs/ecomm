import { createFileRoute } from "@tanstack/react-router"
import { AssistantView } from "@/features/assistant/components/assistant-view"

export const Route = createFileRoute("/_admin/assistant/$id/")({
  component: AssistantConversationPage,
})

function AssistantConversationPage() {
  const id = Number(Route.useParams().id)
  return <AssistantView conversation={id} />
}
