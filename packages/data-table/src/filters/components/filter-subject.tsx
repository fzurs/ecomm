import type { Column, ColumnDataType } from "../core/types"

interface FilterSubjectProps<TData, TType extends ColumnDataType> {
  column: Column<TData, TType>
}

export function FilterSubject<TData, TType extends ColumnDataType>({
  column,
}: FilterSubjectProps<TData, TType>) {
  return (
    <span className="px-2 font-medium whitespace-nowrap select-none">
      {column.displayName}
    </span>
  )
}
