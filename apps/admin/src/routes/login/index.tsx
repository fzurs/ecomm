import { createFileRoute, useNavigate } from "@tanstack/react-router"
import { FullPageSpinner } from "@/components/auth-guard"
import { LoginForm } from "@/components/login-form"
import { afterLoginPath, useSession } from "@/hooks/use-auth"
import * as React from "react"

export const Route = createFileRoute("/login/")({
  component: Page,
})

function Page() {
  const navigate = useNavigate()
  const { status } = useSession()

  React.useEffect(() => {
    if (status === "authenticated") {
      navigate({ href: afterLoginPath(), replace: true })
    }
  }, [status, navigate])

  // Don't flash the form to a user who is already logged in.
  if (status === "loading" || status === "authenticated") {
    return <FullPageSpinner />
  }

  return (
    <div className="flex min-h-svh flex-col items-center justify-center gap-6 bg-background p-6 md:p-10">
      <div className="w-full max-w-sm">
        <LoginForm />
      </div>
    </div>
  )
}
