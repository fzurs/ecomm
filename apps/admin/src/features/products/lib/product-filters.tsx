import { Product } from "@workspace/api-client"
import { createColumnConfigHelper } from "@workspace/data-table/filters"
import { vatRateOptions } from "@/lib/fiscal"
import { featuredIcons } from "@/features/products/components/product-columns"
import { productStatusOptions } from "@/features/products/lib/product-status"

const dtf = createColumnConfigHelper<Product>()

// The column ids are the API params; the operator suffixes come from
// `toQueryParams`. Text goes through the search box (name, SKU, brand...), not
// a filter. Category and brand options come from the API, so
// `ProductsTable` passes them to `useDataTableFilters`.
export const productFilterColumns = [
  dtf
    .option()
    .id("status")
    .accessor((row) => row.status ?? "")
    .displayName("Status")
    .options(productStatusOptions)
    .build(),
  dtf
    .option()
    .id("featured")
    .accessor((row) => String(row.featured ?? false))
    .displayName("Featured")
    .options([
      { label: "Featured", value: "true", icon: featuredIcons.true },
      { label: "Not featured", value: "false", icon: featuredIcons.false },
    ])
    .build(),
  dtf
    .option()
    .id("category")
    .accessor((row) => row.category?.slug ?? "")
    .displayName("Category")
    .build(),
  dtf
    .option()
    .id("brand")
    .accessor((row) => row.brand?.slug ?? "")
    .displayName("Brand")
    .build(),
  dtf
    .number()
    .id("price")
    .accessor((row) => row.price ?? 0)
    .displayName("Price")
    .build(),
  dtf
    .number()
    .id("discount_percent")
    .accessor((row) => row.discount_percent ?? 0)
    .displayName("Discount")
    .min(0)
    .max(100)
    .build(),
  dtf
    .number()
    .id("stock")
    .accessor((row) => row.stock ?? 0)
    .displayName("Stock")
    .min(0)
    .build(),
  dtf
    .option()
    .id("vat_rate")
    .accessor((row) => String(row.vat_rate ?? ""))
    .displayName("IVA")
    .options(
      vatRateOptions.map(({ value, label }) => ({
        value: String(value),
        label,
      }))
    )
    .build(),
  dtf
    .date()
    .id("created_at")
    .accessor((row) => new Date(row.created_at))
    .displayName("Created")
    .build(),
] as const
