import { InvoiceStatus, OrderInvoiceStatus } from "@workspace/api-client"
import { zInvoiceStatus } from "@workspace/api-client/zod"
import { StatusDefinition, statusOptions } from "@/components/status"

// Keyed by the generated enum: a status added in the API fails the typecheck
// until it gets its label and color here.
export const invoiceStatuses: Record<InvoiceStatus, StatusDefinition> = {
  // Queued for the worker, and then on its way to ARCA: settles by itself.
  pending: { label: "Pending", color: "amber" },
  sending: { label: "Sending", color: "violet" },
  authorized: { label: "Authorized", color: "green" },
  rejected: { label: "Rejected", color: "red" },
  // ARCA's answer is unknown: it must be verified, never emitted again.
  unverified: { label: "Unverified", color: "orange" },
}

/** On its way to ARCA: the worker settles it within seconds. */
export function isSettling(
  status: InvoiceStatus | OrderInvoiceStatus | undefined
) {
  return status === "pending" || status === "sending"
}

/**
 * `refetchInterval` for the queries that show vouchers: every few seconds
 * while one is on its way to ARCA, until it settles.
 */
export function settlingRefetchInterval(
  ...statuses: (InvoiceStatus | OrderInvoiceStatus | undefined)[]
) {
  return statuses.some(isSettling) ? 3000 : false
}

// In the API's order, for menus and filters.
export const invoiceStatusOptions = statusOptions(
  zInvoiceStatus.options,
  invoiceStatuses
)
