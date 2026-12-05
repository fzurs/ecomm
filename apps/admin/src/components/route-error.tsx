import { useQueryErrorResetBoundary } from "@tanstack/react-query"
import {
  type ErrorComponentProps,
  Link,
  useRouter,
} from "@tanstack/react-router"
import { Button, buttonVariants } from "@workspace/ui/components/button"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@workspace/ui/components/empty"
import { Spinner } from "@workspace/ui/components/spinner"
import * as React from "react"
import { AppHeader, AppHeaderNav } from "@/components/app-header"
import { getErrorStatus } from "@/lib/utils"

/**
 * A page's query failed (the router's defaultErrorComponent, inside the
 * admin's layout): a 404 (the object doesn't exist, or the URL has a bad id
 * like /invoices/new) shows "not found"; anything else, a retry.
 */
export function RouteError({ error }: ErrorComponentProps) {
  const router = useRouter()
  const queryErrorResetBoundary = useQueryErrorResetBoundary()
  const notFound = getErrorStatus(error) === 404

  // Without the reset, useSuspenseQuery throws the cached error again.
  React.useEffect(() => {
    queryErrorResetBoundary.reset()
  }, [queryErrorResetBoundary])

  return (
    <>
      <AppHeader>
        <AppHeaderNav page={notFound ? "Not found" : "Error"} />
      </AppHeader>
      <Empty className="flex-1">
        <EmptyHeader>
          <EmptyTitle>
            {notFound ? "Page not found" : "Something went wrong"}
          </EmptyTitle>
          <EmptyDescription>
            {notFound
              ? "What you are looking for doesn't exist or was deleted."
              : "The page could not be loaded. Try again."}
          </EmptyDescription>
        </EmptyHeader>
        <EmptyContent>
          {notFound ? (
            <Link to="/" className={buttonVariants({ variant: "outline" })}>
              Go home
            </Link>
          ) : (
            // Runs the loaders again and resets the error boundary.
            <Button variant="outline" onClick={() => router.invalidate()}>
              Try again
            </Button>
          )}
        </EmptyContent>
      </Empty>
    </>
  )
}

/** A URL no route matches: outside the admin's layout, which may not apply. */
export function NotFound() {
  return (
    <Empty className="min-h-svh">
      <EmptyHeader>
        <EmptyTitle>Page not found</EmptyTitle>
        <EmptyDescription>
          What you are looking for doesn&apos;t exist.
        </EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <Link to="/" className={buttonVariants({ variant: "outline" })}>
          Go home
        </Link>
      </EmptyContent>
    </Empty>
  )
}

/** While a page's loader or a suspended query is pending. */
export function RoutePending() {
  return (
    <div className="flex flex-1 items-center justify-center p-6">
      <Spinner className="size-6 text-muted-foreground" />
    </div>
  )
}
