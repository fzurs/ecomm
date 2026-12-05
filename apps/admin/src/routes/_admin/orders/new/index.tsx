import { createFileRoute, useNavigate } from "@tanstack/react-router"
import { AppHeader, AppHeaderNav } from "@/components/app-header"
import {
  OrderCreateForm,
  useOrderCreateForm,
} from "@/features/orders/components/order-create-form"

export const Route = createFileRoute("/_admin/orders/new/")({
  component: OrdersCreatePage,
})

function OrdersCreatePage() {
  const navigate = useNavigate()

  // To the new order: what follows (charging it, invoicing it) is done there.
  const form = useOrderCreateForm({
    onSuccess: (order) =>
      navigate({ to: "/orders/$number", params: { number: order.number } }),
  })

  return (
    <>
      <AppHeader>
        <AppHeaderNav
          parents={[{ label: "Orders", to: "/orders" }]}
          page="Create"
        />
      </AppHeader>
      <main className="@container/main flex flex-1 flex-col">
        <div className="flex flex-col gap-6 px-4 py-6 lg:px-6">
          <div className="typeset">
            <h1>Create order</h1>
          </div>
          <OrderCreateForm form={form} />
        </div>
      </main>
    </>
  )
}
