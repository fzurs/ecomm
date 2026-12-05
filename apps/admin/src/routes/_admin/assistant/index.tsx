import { createFileRoute } from "@tanstack/react-router"
import { AssistantView } from "@/features/assistant/components/assistant-view"

export const Route = createFileRoute("/_admin/assistant/")({
  component: AssistantPage,
})

// A new conversation: its first message creates it and moves to its URL.
function AssistantPage() {
  return <AssistantView conversation={null} />
}
