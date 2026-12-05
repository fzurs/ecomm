import { createFileRoute } from "@tanstack/react-router"
import { useState } from "react"
import { PlusIcon } from "lucide-react"

import { Button } from "@workspace/ui/components/button"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@workspace/ui/components/dialog"
import {
  AppHeader,
  AppHeaderActions,
  AppHeaderNav,
} from "@/components/app-header"
import { RowActionsProvider } from "@/context/row-actions-provider"

import {
  ProductCreateForm,
  useProductCreateForm,
} from "@/features/products/components/product-create-form"
import { ProductsTable } from "@/features/products/components/products-table"
import { ProductEditDrawer } from "@/features/products/components/product-edit-drawer"
import { ProductViewDrawer } from "@/features/products/components/product-view-drawer"
import { ProductDeleteAlertDialog } from "@/features/products/components/product-delete-alert-dialog"

export const Route = createFileRoute("/_admin/products/")({
  component: ProductsPage,
})

function ProductsPage() {
  return (
    <RowActionsProvider>
      <AppHeader>
        <AppHeaderNav page="Products" />
        <AppHeaderActions>
          <CreateProductDialog />
        </AppHeaderActions>
      </AppHeader>
      <main className="@container/main flex flex-1 flex-col gap-6 px-4 py-6 lg:px-6">
        <ProductsTable />
        <ProductViewDrawer />
        <ProductEditDrawer />
        <ProductDeleteAlertDialog />
      </main>
    </RowActionsProvider>
  )
}

function CreateProductDialog() {
  const [open, setOpen] = useState(false)

  const form = useProductCreateForm({ onSuccess: () => setOpen(false) })

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button size="sm" />}>
        <PlusIcon />
        Create
      </DialogTrigger>
      <DialogContent
        onAnimationEnd={(e) => {
          if (!open && e.animationName === "exit") form.reset()
        }}
      >
        <DialogHeader>
          <DialogTitle>Create product</DialogTitle>
          <DialogDescription className="sr-only">
            Fill in the basic details to quickly add a new product to your
            catalog.
          </DialogDescription>
        </DialogHeader>
        <ProductCreateForm form={form} />
        <DialogFooter>
          <DialogClose render={<Button variant="outline" />}>
            Cancel
          </DialogClose>
          <form.AppForm>
            <form.SubmitButton>Save</form.SubmitButton>
          </form.AppForm>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
