import { createFileRoute, useNavigate } from "@tanstack/react-router"
import { useSuspenseQuery } from "@tanstack/react-query"
import { InvoiceDetail } from "@workspace/api-client"
import { invoicesRetrieveOptions } from "@workspace/api-client/query"
import {
  Alert,
  AlertDescription,
  AlertTitle,
} from "@workspace/ui/components/alert"
import { CircleAlertIcon } from "lucide-react"
import { AppHeader, AppHeaderNav } from "@/components/app-header"
import {
  DebitNoteForm,
  useDebitNoteForm,
} from "@/features/invoices/components/debit-note-form"
import { voucherName } from "@/features/invoices/lib/voucher-type"

export const Route = createFileRoute("/_admin/invoices/$id/debit-note/")({
  loader: ({ context: { queryClient }, params }) =>
    queryClient.ensureQueryData(
      invoicesRetrieveOptions({ path: { id: Number(params.id) } })
    ),
  component: DebitNotePage,
})

function DebitNotePage() {
  const params = Route.useParams()
  const { data: invoice } = useSuspenseQuery(
    invoicesRetrieveOptions({ path: { id: Number(params.id) } })
  )

  return (
    <>
      <AppHeader>
        <AppHeaderNav
          parents={[
            { label: "Invoices", to: "/invoices" },
            {
              label: voucherName(invoice),
              to: "/invoices/$id",
              params: { id: String(invoice.id) },
            },
          ]}
          page="Debit note"
        />
      </AppHeader>
      <main className="@container/main flex flex-1 flex-col">
        <div className="flex flex-col gap-6 px-4 py-6 lg:px-6">
          <div className="typeset">
            <h1>Debit note</h1>
            <p>
              For {voucherName(invoice)}, to {invoice.receptor_name}.
            </p>
          </div>
          {invoice.notes_unavailable_reason ? (
            <Alert variant="destructive">
              <CircleAlertIcon />
              <AlertTitle>No notes on this voucher</AlertTitle>
              <AlertDescription>
                {invoice.notes_unavailable_reason}
              </AlertDescription>
            </Alert>
          ) : (
            <DebitNoteFormSection invoice={invoice} />
          )}
        </div>
      </main>
    </>
  )
}

function DebitNoteFormSection({ invoice }: { invoice: InvoiceDetail }) {
  const navigate = useNavigate()
  const form = useDebitNoteForm({
    invoice,
    onSuccess: (note) =>
      navigate({ to: "/invoices/$id", params: { id: String(note.id) } }),
  })

  return <DebitNoteForm form={form} invoice={invoice} />
}
