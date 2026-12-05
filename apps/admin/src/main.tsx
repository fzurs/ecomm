import "@/lib/api-setup"
import "@/styles.css"
import {
  createRouter,
  parseSearchWith,
  RouterProvider,
  stringifySearchWith,
} from "@tanstack/react-router"
import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { queryClient } from "@/components/react-query-provider"
import { RouteError, RoutePending } from "@/components/route-error"
import { routeTree } from "@/routeTree.gen"

const router = createRouter({
  routeTree,
  context: { queryClient },
  // Every page's, inside the admin's layout (/login has nothing to fail).
  defaultErrorComponent: RouteError,
  defaultPendingComponent: RoutePending,
  // The loaders only warm TanStack Query's cache, which decides what's fresh.
  defaultPreloadStaleTime: 0,
  defaultPreload: "intent",
  scrollRestoration: true,
  // The search params stay strings: nuqs owns them and parses each one. The
  // default JSON-parses them, and nuqs' adapter turns the array of
  // `?filters=[...]` (useFiltersState) into "[object Object]".
  parseSearch: parseSearchWith((value) => value),
  stringifySearch: stringifySearchWith(JSON.stringify),
})

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router
  }
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <RouterProvider router={router} />
  </StrictMode>
)
