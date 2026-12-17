import { Play, RotateCcw, Terminal } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Collapsible, CollapsibleContent } from "@/components/ui/collapsible";
import { Kbd } from "@/components/ui/kbd";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";

export function SqlConsole({
  open,
  db,
  value,
  onChange,
  onRun,
  onClear,
  isRunning,
  sqlMeta,
  sqlError,
}) {
  const handleKeyDown = (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      if (value.trim() && !isRunning) onRun();
    }
  };

  return (
    <Collapsible open={open}>
      <CollapsibleContent>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-3">
            <CardTitle className="flex items-center gap-2 text-sm font-medium">
              <Terminal className="size-4 text-muted-foreground" />
              SQL Console
              {db && (
                <Badge variant="secondary" className="font-mono text-xs">
                  {db}
                </Badge>
              )}
            </CardTitle>
            {sqlMeta && (
              <Badge variant="outline" className="font-mono text-xs tabular-nums">
                {sqlMeta}
              </Badge>
            )}
          </CardHeader>
          <CardContent className="space-y-3">
            <Textarea
              value={value}
              onChange={(e) => onChange(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="SELECT * FROM ... LIMIT 50;"
              rows={3}
              className="font-mono text-xs"
              aria-label="SQL query editor"
            />
            {sqlError && (
              <Alert variant="destructive">
                <AlertDescription className="font-mono text-xs">{sqlError}</AlertDescription>
              </Alert>
            )}
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
                Press <Kbd>Ctrl</Kbd>+<Kbd>Enter</Kbd> to execute
              </span>
              <div className="flex items-center gap-2">
                <Button type="button" variant="outline" size="sm" onClick={onClear} disabled={!value || isRunning}>
                  <RotateCcw className="size-3.5" />
                  Clear
                </Button>
                <Button type="button" size="sm" onClick={onRun} disabled={!value.trim() || isRunning}>
                  {isRunning ? <Spinner /> : <Play className="size-3.5" />}
                  Run query
                </Button>
              </div>
            </div>
          </CardContent>
        </Card>
      </CollapsibleContent>
    </Collapsible>
  );
}

export default SqlConsole;
