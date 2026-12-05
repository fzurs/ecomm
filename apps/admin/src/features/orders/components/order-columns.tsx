import { EmptyCell } from "@/components/empty-cell"
import { formatPrice } from "@/lib/utils"
import { DataTableColumnDef } from "@workspace/data-table/types/data-table"
import { Order } from "@workspace/api-client"
import { Avatar, AvatarFallback } from "@workspace/ui/components/avatar"
import { Button, buttonVariants } from "@workspace/ui/components/button"
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@workspace/ui/components/popover"
import { format } from "date-fns"
import { Link } from "@tanstack/react-router"
import { OrderInvoiceStatusBadge } from "@/features/orders/components/order-invoice-status-badge"
import { OrderItemsTable } from "@/features/orders/components/order-items-table"
import { OrderRowActions } from "@/features/orders/components/order-row-actions"
import { OrderStatusBadge } from "@/features/orders/components/order-status-badge"
import { cn } from "cn"
import { useRowActions } from "@/context/row-actions-provider"
import { MediaAvatarImage } from "@/components/media-avatar-image"

export const orderColumns = [
  {
    accessorKey: "number",
    header: "Order",
    cell: ({ row }) => <TableCellViewer order={row.original} />,
    enableSorting: false,
    enableHiding: false,
  },
  {
    accessorKey: "total",
    header: "Total",
    cell: ({ row }) => formatPrice(row.original.total),
    meta: {
      align: "right",
      className: "font-semibold",
    },
    enableHiding: false,
  },
  {
    accessorKey: "status",
    header: "Status",
    cell: ({ row }) => {
      const status = row.original.status
      if (!status) return <EmptyCell label="No status" />

      return <OrderStatusBadge status={status} />
    },
  },
  {
    accessorKey: "invoice_status",
    header: "Invoice",
    cell: ({ row }) => <OrderInvoiceStatusBadge order={row.original} />,
    enableSorting: false,
  },
  {
    accessorKey: "items",
    header: "Items",
    cell: ({ row }) => {
      const orderItems = row.original.items
      return (
        <Popover>
          <PopoverTrigger
            render={
              <Button variant="ghost" size="sm" className="font-normal" />
            }
          >
            {orderItems.length} item{orderItems.length > 1 && "s"}
          </PopoverTrigger>
          <PopoverContent className="w-auto p-1">
            <OrderItemsTable variant="compact" orderItems={orderItems} />
          </PopoverContent>
        </Popover>
      )
    },
    enableSorting: false,
    meta: {
      align: "center",
    },
  },
  {
    accessorKey: "customer",
    header: "Customer",
    cell: ({ row }) => {
      const customer = row.original.customer_detail
      return (
        <div className="flex items-center gap-2">
          <Avatar size="sm">
            {customer.image && (
              <MediaAvatarImage
                src={customer.image}
                thumbnail={customer.image_thumbnail}
                size={24}
              />
            )}
            <AvatarFallback />
          </Avatar>
          <Link
            to="/customers/$id"
            params={{ id: String(customer.id) }}
            className={cn(
              buttonVariants({
                variant: "link",
                size: "sm",
              }),
              "px-0"
            )}
          >
            {customer.name}
          </Link>
        </div>
      )
    },
  },
  {
    accessorKey: "created_at",
    header: "Created",
    cell: ({ row }) => format(row.original.created_at, "MMM dd"),
    meta: { className: "text-muted-foreground" },
  },
  {
    id: "actions",
    header: () => <span className="sr-only">Actions</span>,
    cell: ({ row }) => <OrderRowActions item={row.original} />,
    enableHiding: false,
  },
] satisfies DataTableColumnDef<Order>[]

function TableCellViewer({ order }: { order: Order }) {
  const { openAction } = useRowActions<Order>()

  return (
    <Button
      size="sm"
      variant="link"
      className="px-0 font-medium"
      onClick={() => openAction("view", order)}
    >
      {order.number}
    </Button>
  )
}
