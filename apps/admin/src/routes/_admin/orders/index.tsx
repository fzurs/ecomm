import { createFileRoute } from "@tanstack/react-router"
import {
  keepPreviousData,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query"
import {
  ordersListOptions,
  ordersListQueryKey,
} from "@workspace/api-client/query"
import { orderColumns } from "@/features/orders/components/order-columns"
import { useDataTable } from "@workspace/data-table/hooks/use-data-table"
import {
  AppHeader,
  AppHeaderActions,
  AppHeaderNav,
} from "@/components/app-header"
import { DataTable } from "@workspace/data-table/components/data-table"
import { buttonVariants } from "@workspace/ui/components/button"
import { Link } from "@tanstack/react-router"
import { useMemo } from "react"
import { PlusIcon } from "lucide-react"
import { OrdersListData } from "@workspace/api-client"
import { useDebounce } from "@/hooks/use-debounce"
import { useFiltersState } from "@/hooks/use-filters-state"
import { useOrdering } from "@/hooks/use-ordering"
import { usePagination } from "@/hooks/use-pagination"
import { DataTableAdvancedToolbar } from "@workspace/data-table/components/data-table-advanced-toolbar"
import {
  DataTableFilter,
  toQueryParams,
  useDataTableFilters,
} from "@workspace/data-table/filters"
import { SearchInput } from "@/components/search-input"
import { useSearch } from "@/hooks/use-search"
import { RowActionsProvider } from "@/context/row-actions-provider"
import { OrderDeleteAlertDialog } from "@/features/orders/components/order-delete-alert-dialog"
import { OrderInvoiceRowDialog } from "@/features/orders/components/order-invoice-dialog"
import { OrderViewDrawer } from "@/features/orders/components/order-view-drawer"
import { useOrderFilterOptions } from "@/features/orders/hooks/use-order-filter-options"
import { orderFilterColumns } from "@/features/orders/lib/order-filters"
import { settlingRefetchInterval } from "@/features/invoices/lib/invoice-status"

export const Route = createFileRoute("/_admin/orders/")({
  component: OrdersPage,
})

const DEBOUNCE_DELAY = 300

function OrdersPage() {
  const queryClient = useQueryClient()

  const pagination = usePagination()
  const ordering = useOrdering()
  const [search, setSearch] = useSearch()
  const [filters, setFilters] = useFiltersState(orderFilterColumns)
  const filterOptions = useOrderFilterOptions()

  const queryFilters = useMemo<OrdersListData["query"]>(
    () => ({ ...toQueryParams(filters), ordering, search }),
    [filters, ordering, search]
  )

  const debouncedQueryFilters = useDebounce(queryFilters, DEBOUNCE_DELAY)

  const query = useMemo<OrdersListData["query"]>(
    () => ({
      ...debouncedQueryFilters,
      ...pagination,
    }),
    [debouncedQueryFilters, pagination]
  )

  const immediateQuery = useMemo(
    () => ({
      ...queryFilters,
      ...pagination,
    }),
    [queryFilters, pagination]
  )

  const isCached = useMemo(
    () =>
      queryClient.getQueryData(
        ordersListQueryKey({ query: immediateQuery })
      ) !== undefined,
    [queryClient, immediateQuery]
  )

  const activeFilters = isCached ? immediateQuery : query

  const { data } = useQuery({
    ...ordersListOptions({ query: activeFilters }),
    placeholderData: keepPreviousData,
    refetchInterval: (query) =>
      settlingRefetchInterval(
        ...(query.state.data?.results ?? []).map((o) => o.invoice_status)
      ),
  })

  const table = useDataTable({
    data,
    columns: orderColumns,
  })

  const hasFilters = filters.length > 0 || search !== ""
  const clearFilters = () => {
    setFilters([])
    setSearch("")
  }

  const dataTableFilters = useDataTableFilters({
    strategy: "server",
    data: data?.results ?? [],
    columnsConfig: orderFilterColumns,
    filters,
    onFiltersChange: setFilters,
    options: filterOptions,
  })

  return (
    <RowActionsProvider>
      <AppHeader>
        <AppHeaderNav page="Orders" />
        <AppHeaderActions>
          <Link to="/orders/new" className={buttonVariants({ size: "sm" })}>
            <PlusIcon />
            Create
          </Link>
        </AppHeaderActions>
      </AppHeader>
      <main className="@container/main flex flex-1 flex-col gap-6 px-4 py-6 lg:px-6">
        <DataTable
          table={table}
          onClearFilters={hasFilters ? clearFilters : undefined}
        >
          <DataTableAdvancedToolbar table={table}>
            <SearchInput
              className="w-64"
              value={search}
              onValueChange={setSearch}
              count={data?.count}
              placeholder="Search orders..."
            />
            <DataTableFilter {...dataTableFilters} />
          </DataTableAdvancedToolbar>
        </DataTable>
        <OrderViewDrawer />
        <OrderDeleteAlertDialog />
        <OrderInvoiceRowDialog />
      </main>
    </RowActionsProvider>
  )
}
