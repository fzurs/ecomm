import { createFileRoute } from "@tanstack/react-router"
import { AppHeader, AppHeaderNav } from "@/components/app-header"
import { useSuspenseQuery } from "@tanstack/react-query"
import { invoicesRetrieveOptions } from "@workspace/api-client/query"
import { format } from "date-fns"
import { CalendarIcon } from "lucide-react"
import { ArcaMessages } from "@/features/invoices/components/arca-messages"
import { InvoiceActions } from "@/features/invoices/components/invoice-actions"
import { InvoiceDetails } from "@/features/invoices/components/invoice-details"
import { InvoiceLinesTable } from "@/features/invoices/components/invoice-lines-table"
import { InvoiceStatusBadge } from "@/features/invoices/components/invoice-status-badge"
import { RelatedVouchers } from "@/features/invoices/components/related-vouchers"
import { VoucherTypeBadge } from "@/features/invoices/components/voucher-type-badge"
import { voucherName } from "@/features/invoices/lib/voucher-type"
import { settlingRefetchInterval } from "@/features/invoices/lib/invoice-status"

export const Route = createFileRoute("/_admin/invoices/$id/")({
  loader: ({ context: { queryClient }, params }) =>
    queryClient.ensureQueryData(
      invoicesRetrieveOptions({ path: { id: Number(params.id) } })
    ),
  component: InvoiceDetailPage,
})

function InvoiceDetailPage() {
  const params = Route.useParams()
  const { data: invoice } = useSuspenseQuery({
    ...invoicesRetrieveOptions({ path: { id: Number(params.id) } }),
    refetchInterval: (query) =>
      settlingRefetchInterval(query.state.data?.status),
  })

  return (
    <>
      <AppHeader>
        <AppHeaderNav
          parents={[{ label: "Invoices", to: "/invoices" }]}
          page={voucherName(invoice)}
        />
      </AppHeader>
      <main className="@container/main flex flex-1 flex-col">
        {/* One column; on a wide main, the header and details on a narrow
            left column and the lines on the right. The DOM keeps the
            one-column order (lines before details): the grid places them. */}
        <div className="flex flex-col gap-6 px-4 py-6 lg:px-6 @7xl/main:grid @7xl/main:grid-cols-[26rem_minmax(0,1fr)] @7xl/main:grid-rows-[auto_1fr] @7xl/main:items-start @7xl/main:gap-x-10">
          {/* Header */}
          <div className="flex flex-col gap-6 @7xl/main:col-start-1 @7xl/main:row-start-1">
            <div className="flex flex-col gap-4">
              <div className="typeset">
                <h1>{voucherName(invoice)}</h1>
                <p className="mt-2 flex items-center gap-2 text-muted-foreground">
                  <CalendarIcon className="size-4" />
                  Created {format(invoice.created_at, "MMMM dd, yyyy - p")}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <VoucherTypeBadge voucherType={invoice.voucher_type} />
                <InvoiceStatusBadge status={invoice.status} />
              </div>
            </div>
            <InvoiceActions invoice={invoice} />
          </div>

          {/* The related vouchers are tables too: they need the width. */}
          <div className="flex flex-col gap-6 @7xl/main:col-start-2 @7xl/main:row-span-2 @7xl/main:row-start-1">
            <ArcaMessages invoice={invoice} />
            <section className="flex flex-col gap-4">
              <div className="typeset">
                <h2>Lines</h2>
              </div>
              <InvoiceLinesTable lines={invoice.lines} amounts={invoice} />
            </section>
            {invoice.associated_invoice && (
              <section className="flex flex-col gap-4">
                <div className="typeset">
                  <h2>Associated invoice</h2>
                </div>
                <RelatedVouchers vouchers={[invoice.associated_invoice]} />
              </section>
            )}
            {invoice.notes.length > 0 && (
              <section className="flex flex-col gap-4">
                <div className="typeset">
                  <h2>Notes</h2>
                </div>
                <RelatedVouchers vouchers={invoice.notes} />
              </section>
            )}
          </div>

          <section className="flex flex-col gap-4 @7xl/main:col-start-1 @7xl/main:row-start-2">
            <div className="typeset">
              <h2>Details</h2>
            </div>
            <InvoiceDetails invoice={invoice} />
          </section>
        </div>
      </main>
    </>
  )
}
