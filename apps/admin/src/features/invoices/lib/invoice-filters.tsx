import { Invoice } from "@workspace/api-client"
import { createColumnConfigHelper } from "@workspace/data-table/filters"
import { invoiceStatusOptions } from "@/features/invoices/lib/invoice-status"
import { voucherTypeOptions } from "@/features/invoices/lib/voucher-type"

const dtf = createColumnConfigHelper<Invoice>()

// The column ids are the API params; the operator suffixes come from
// `toQueryParams`. Customer options come from the API, so the invoices page
// passes them to `useDataTableFilters`. Text goes through the search box.
export const invoiceFilterColumns = [
  dtf
    .option()
    .id("status")
    .accessor((row) => row.status)
    .displayName("Status")
    .options(invoiceStatusOptions)
    .build(),
  dtf
    .option()
    .id("voucher_type")
    .accessor((row) => String(row.voucher_type))
    .displayName("Type")
    .options(voucherTypeOptions)
    .build(),
  dtf
    .option()
    .id("customer")
    .accessor((row) => String(row.customer.id))
    .displayName("Customer")
    .build(),
  dtf
    .number()
    .id("total_amount")
    .accessor((row) => Number(row.total_amount))
    .displayName("Total")
    .build(),
  dtf
    .date()
    .id("issue_date")
    .accessor((row) => (row.issue_date ? new Date(row.issue_date) : undefined))
    .displayName("Issued")
    .build(),
] as const
