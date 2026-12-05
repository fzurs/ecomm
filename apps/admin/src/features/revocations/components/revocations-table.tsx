import { keepPreviousData, useQuery } from "@tanstack/react-query"
import { RevocationsListData } from "@workspace/api-client"
import { revocationsListOptions } from "@workspace/api-client/query"
import { DataTable } from "@workspace/data-table/components/data-table"
import { DataTableAdvancedToolbar } from "@workspace/data-table/components/data-table-advanced-toolbar"
import {
  DataTableFilter,
  toQueryParams,
  useDataTableFilters,
} from "@workspace/data-table/filters"
import { useDataTable } from "@workspace/data-table/hooks/use-data-table"
import { useMemo } from "react"
import { SearchInput } from "@/components/search-input"
import { useDebounce } from "@/hooks/use-debounce"
import { useFiltersState } from "@/hooks/use-filters-state"
import { useOrdering } from "@/hooks/use-ordering"
import { usePagination } from "@/hooks/use-pagination"
import { useSearch } from "@/hooks/use-search"
import { revocationColumns } from "@/features/revocations/components/revocation-columns"
import { revocationFilterColumns } from "@/features/revocations/lib/revocation-filters"

export function RevocationsTable() {
  const ordering = useOrdering()
  const pagination = usePagination()
  const [search, setSearch] = useSearch()
  const [filters, setFilters] = useFiltersState(revocationFilterColumns)

  const debouncedSearch = useDebounce(search, 300)

  const queryFilters = useMemo<RevocationsListData["query"]>(
    () => ({
      ...toQueryParams(filters),
      ...pagination,
      ordering,
      search: debouncedSearch || undefined,
    }),
    [filters, pagination, ordering, debouncedSearch]
  )

  const { data } = useQuery({
    ...revocationsListOptions({ query: queryFilters }),
    placeholderData: keepPreviousData,
  })

  const table = useDataTable({ data, columns: revocationColumns })

  const hasFilters = filters.length > 0 || search !== ""
  const clearFilters = () => {
    setFilters([])
    setSearch("")
  }

  const dataTableFilters = useDataTableFilters({
    strategy: "server",
    data: data?.results ?? [],
    columnsConfig: revocationFilterColumns,
    filters,
    onFiltersChange: setFilters,
  })

  return (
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
          placeholder="Search requests..."
        />
        <DataTableFilter {...dataTableFilters} />
      </DataTableAdvancedToolbar>
    </DataTable>
  )
}
