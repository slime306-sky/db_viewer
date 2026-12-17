// From satnaing/shadcn-admin (MIT), converted to JavaScript; icons mapped to lucide.
"use no memo"; // TanStack Table mutates the `table` object in place; the React Compiler would cache stale values.
import { SlidersHorizontal as MixerHorizontalIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger
} from "@/components/ui/dropdown-menu";
function DataTableViewOptions({
  table
}) {
  return <DropdownMenu modal={false}>
      <DropdownMenuTrigger asChild>
        <Button
    variant='outline'
    size='sm'
    className='ms-auto hidden h-8 lg:flex'
  >
          <MixerHorizontalIcon className='size-4' />
          View
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align='end' className='w-37.5'>
        <DropdownMenuLabel>Toggle columns</DropdownMenuLabel>
        <DropdownMenuSeparator />
        {table.getAllColumns().filter(
    (column) => typeof column.accessorFn !== "undefined" && column.getCanHide()
  ).map((column) => {
    return <DropdownMenuCheckboxItem
      key={column.id}
      className='capitalize'
      checked={column.getIsVisible()}
      onCheckedChange={(value) => column.toggleVisibility(!!value)}
    >
                {column.id}
              </DropdownMenuCheckboxItem>;
  })}
      </DropdownMenuContent>
    </DropdownMenu>;
}
export {
  DataTableViewOptions
};
