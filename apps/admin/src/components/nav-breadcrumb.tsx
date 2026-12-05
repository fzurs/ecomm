import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@workspace/ui/components/breadcrumb"
import { Link, type LinkOptions } from "@tanstack/react-router"
import React from "react"

/** A parent page: its label and where it is, as `<Link>` takes it. */
type NavLink = { label: string } & LinkOptions

/**
 * `parents` are the links leading to the current `page`, in order. It stays on
 * one line: a long `page` is truncated.
 */
function NavBreadcrumb({
  parents = [],
  page,
}: {
  parents?: NavLink[]
  page: string
}) {
  return (
    <Breadcrumb className="min-w-0">
      <BreadcrumbList className="flex-nowrap">
        {parents.map(({ label, ...link }) => (
          <React.Fragment key={label}>
            <BreadcrumbItem className="shrink-0">
              <BreadcrumbLink render={<Link {...link} />}>
                {label}
              </BreadcrumbLink>
            </BreadcrumbItem>
            <BreadcrumbSeparator />
          </React.Fragment>
        ))}
        <BreadcrumbItem className="min-w-0">
          <BreadcrumbPage className="truncate" title={page}>
            {page}
          </BreadcrumbPage>
        </BreadcrumbItem>
      </BreadcrumbList>
    </Breadcrumb>
  )
}

export { NavBreadcrumb }
