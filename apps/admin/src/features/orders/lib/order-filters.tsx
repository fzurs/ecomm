import { Order } from "@workspace/api-client"
import { createColumnConfigHelper } from "@workspace/data-table/filters"
import { orderInvoiceStatusOptions } from "@/features/orders/lib/order-invoice-status"
import { orderStatusOptions } from "@/features/orders/lib/order-status"

const dtf = createColumnConfigHelper<Order>()

// The column ids are the API params; the operator suffixes come from
// `toQueryParams`. Customer options come from the API, so the orders page
// passes them to `useDataTableFilters`. Text goes through the search box.
export const orderFilterColumns = [
  dtf
    .option()
    .id("status")
    .accessor((row) => row.status ?? "")
    .displayName("Status")
    .options(orderStatusOptions)
    .build(),
  dtf
    .option()
    .id("invoice_status")
    .accessor((row) => row.invoice_status)
    .displayName("Invoice")
    .options(orderInvoiceStatusOptions)
    .build(),
  dtf
    .option()
    .id("customer")
    .accessor((row) => String(row.customer))
    .displayName("Customer")
    .build(),
  dtf
    .number()
    .id("total")
    .accessor((row) => row.total)
    .displayName("Total")
    .build(),
  dtf
    .date()
    .id("created_at")
    .accessor((row) => new Date(row.created_at))
    .displayName("Created")
    .build(),
] as const
