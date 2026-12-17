import { useState } from "react";
import { Database, Search, Table2, X } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupInput } from "@/components/ui/input-group";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
} from "@/components/ui/sidebar";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/States";

export function TableSidebar({
  title,
  databases,
  activeDb,
  onSelectDb,
  tables,
  activeTable,
  onSelectTable,
  isLoading,
  isError,
  error,
  onRetry,
}) {
  const [filter, setFilter] = useState("");
  const needle = filter.trim().toLowerCase();
  const visibleTables = needle
    ? tables.filter((t) => t.name.toLowerCase().includes(needle))
    : tables;

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader className="gap-3 border-b p-3">
        <div className="flex items-center gap-2.5 px-1">
          <div className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-sidebar-primary text-sidebar-primary-foreground">
            <Database className="size-4" />
          </div>
          <div className="grid flex-1 text-left text-sm leading-tight group-data-[collapsible=icon]:hidden">
            <span className="truncate font-semibold">{title || "Database Viewer"}</span>
            <span className="truncate text-xs text-muted-foreground tabular-nums">
              {databases.length} database{databases.length === 1 ? "" : "s"}
            </span>
          </div>
        </div>

        {databases.length > 0 && (
          <div className="group-data-[collapsible=icon]:hidden">
            <Select value={activeDb} onValueChange={onSelectDb}>
              <SelectTrigger className="h-8 w-full font-mono text-xs" aria-label="Select database">
                <SelectValue placeholder="Select database" />
              </SelectTrigger>
              <SelectContent>
                {databases.map((name) => (
                  <SelectItem key={name} value={name} className="font-mono text-xs">
                    {name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        )}

        <div className="group-data-[collapsible=icon]:hidden">
          <InputGroup>
            <InputGroupAddon align="inline-start">
              <Search className="size-3.5 text-muted-foreground" />
            </InputGroupAddon>
            <InputGroupInput
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              placeholder="Filter tables..."
              className="h-8 text-xs"
              aria-label="Filter tables"
            />
            {filter && (
              <InputGroupAddon align="inline-end">
                <InputGroupButton size="icon-xs" onClick={() => setFilter("")} aria-label="Clear table filter">
                  <X className="size-3" />
                </InputGroupButton>
              </InputGroupAddon>
            )}
          </InputGroup>
        </div>
      </SidebarHeader>

      <SidebarContent>
        <SidebarGroup className="flex-1 overflow-hidden">
          <SidebarGroupLabel className="flex items-center justify-between">
            <span>Tables</span>
            <Badge variant="outline" className="font-mono text-[10px] tabular-nums">
              {visibleTables.length}
            </Badge>
          </SidebarGroupLabel>
          <SidebarGroupContent className="h-full">
            <ScrollArea className="h-[calc(100svh-14.5rem)]">
              {isError ? (
                <div className="p-2 group-data-[collapsible=icon]:hidden">
                  <ErrorState title="Failed to load tables" message={error?.message} onRetry={onRetry} />
                </div>
              ) : isLoading ? (
                <div className="space-y-1.5 p-2">
                  {Array.from({ length: 8 }, (_, i) => (
                    <Skeleton key={i} className="h-7 w-full" />
                  ))}
                </div>
              ) : visibleTables.length === 0 ? (
                <div className="p-2 group-data-[collapsible=icon]:hidden">
                  <EmptyState
                    className="border-0 py-6"
                    title={needle ? "No matching tables" : "No tables"}
                    description={needle ? `No table matches "${filter}".` : "This database has no visible tables."}
                  />
                </div>
              ) : (
                <SidebarMenu>
                  {visibleTables.map((t) => (
                    <SidebarMenuItem key={t.name}>
                      <SidebarMenuButton
                        isActive={t.name === activeTable}
                        tooltip={`${t.name} (${t.rows})`}
                        onClick={() => onSelectTable(t.name)}
                      >
                        <Table2 className="size-4 shrink-0" />
                        <span className="truncate font-mono text-xs">{t.name}</span>
                      </SidebarMenuButton>
                      <SidebarMenuBadge className="font-mono text-[11px] tabular-nums">
                        {t.rows}
                      </SidebarMenuBadge>
                    </SidebarMenuItem>
                  ))}
                </SidebarMenu>
              )}
            </ScrollArea>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>
      <SidebarRail />
    </Sidebar>
  );
}

export default TableSidebar;
