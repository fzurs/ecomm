import { RevocationRequest } from "@workspace/api-client"
import { createColumnConfigHelper } from "@workspace/data-table/filters"
import { CalendarIcon, CircleDotDashedIcon } from "lucide-react"
import { revocationStatusOptions } from "@/features/revocations/lib/revocation-status"

const dtf = createColumnConfigHelper<RevocationRequest>()

// The column ids are the API params; the operator suffixes come from
// `toQueryParams`. Text goes through the search box.
export const revocationFilterColumns = [
  dtf
    .option()
    .id("status")
    .accessor((row) => row.status)
    .displayName("Status")
    .icon(CircleDotDashedIcon)
    .options(revocationStatusOptions)
    .build(),
  dtf
    .date()
    .id("created_at")
    .accessor((row) => new Date(row.created_at))
    .displayName("Requested")
    .icon(CalendarIcon)
    .build(),
] as const
