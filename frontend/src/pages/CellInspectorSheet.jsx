import { useMemo, useState } from "react";
import { Check, Copy } from "lucide-react";
import { toast } from "react-toastify";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { DetailSheet } from "@/components/DetailSheet";
import { copyToClipboard } from "@/utils/clipboard";

export function CellInspectorSheet({ cell, onClose }) {
  const [copied, setCopied] = useState(false);

  const { rawText, prettyJson, isJson } = useMemo(() => {
    const raw = cell?.value === null || cell?.value === undefined ? "null" : String(cell.value);
    try {
      const parsed = JSON.parse(raw);
      if (parsed && typeof parsed === "object") {
        return { rawText: raw, prettyJson: JSON.stringify(parsed, null, 2), isJson: true };
      }
    } catch {
      // Plain scalar value
    }
    return { rawText: raw, prettyJson: null, isJson: false };
  }, [cell]);

  const handleCopy = async (text) => {
    const ok = await copyToClipboard(text);
    if (ok) {
      setCopied(true);
      toast.success("Copied value to clipboard");
      setTimeout(() => setCopied(false), 1400);
    }
  };

  return (
    <DetailSheet
      title={cell?.column || "Cell value"}
      description={
        cell?.value === null
          ? "SQL NULL value"
          : `${typeof cell?.value} · ${rawText.length.toLocaleString()} character${rawText.length === 1 ? "" : "s"}`
      }
      onClose={onClose}
      footer={
        <div className="flex w-full items-center justify-between gap-2">
          <Badge variant="outline" className="font-mono text-xs">
            {isJson ? "JSON" : cell?.value === null ? "NULL" : typeof cell?.value}
          </Badge>
          <Button onClick={() => handleCopy(isJson ? prettyJson : rawText)}>
            {copied ? <Check className="size-4" /> : <Copy className="size-4" />}
            {copied ? "Copied" : "Copy value"}
          </Button>
        </div>
      }
    >
      {isJson ? (
        <Tabs defaultValue="pretty" className="w-full">
          <TabsList>
            <TabsTrigger value="pretty">Formatted JSON</TabsTrigger>
            <TabsTrigger value="raw">Raw</TabsTrigger>
          </TabsList>
          <TabsContent value="pretty">
            <pre className="max-h-[65svh] overflow-auto rounded-md border bg-muted/50 p-3 font-mono text-xs break-all whitespace-pre-wrap">
              {prettyJson}
            </pre>
          </TabsContent>
          <TabsContent value="raw">
            <pre className="max-h-[65svh] overflow-auto rounded-md border bg-muted/50 p-3 font-mono text-xs break-all whitespace-pre-wrap">
              {rawText}
            </pre>
          </TabsContent>
        </Tabs>
      ) : (
        <pre className="max-h-[70svh] overflow-auto rounded-md border bg-muted/50 p-3 font-mono text-xs break-all whitespace-pre-wrap">
          {rawText}
        </pre>
      )}
    </DetailSheet>
  );
}

export default CellInspectorSheet;
