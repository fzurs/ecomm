import { Button } from "@workspace/ui/components/button"
import { useLocation } from "@tanstack/react-router"
import { AssistantIcon } from "@/components/assistant/assistant-icon"
import { useAssistant } from "@/components/assistant/assistant-provider"

export function AssistantTrigger() {
  const { isEnabled, setOpen } = useAssistant()
  const { pathname } = useLocation()
  // The assistant page already shows the conversation.
  if (!isEnabled || pathname.startsWith("/assistant")) return null
  return (
    <Button
      variant="ghost"
      size="sm"
      // On mobile only the icon shows, in a square button like icon-sm.
      className="max-sm:w-8 max-sm:px-0"
      onClick={() => setOpen(true)}
      title="Assistant (⌘J)"
    >
      <AssistantIcon />
      <span className="max-sm:sr-only">Assistant</span>
    </Button>
  )
}
