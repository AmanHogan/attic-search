"use client";

import { ChevronDown, Database, FileSearch } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Markdown } from "@/components/chat/markdown";
import { FileThumb } from "@/components/file-thumb";
import { PdfLink } from "@/components/pdf-link";
import { Button } from "@/components/ui/button";
import { formatDates, type SearchHit } from "@/lib/api";
import { cn } from "@/lib/utils";

/** What the user asked, with the standalone question a follow-up was searched as. */
export function UserMessage({ text, standalone }: { text: string; standalone?: string | null }) {
  return (
    <div className="flex flex-col items-end gap-1">
      <div className="max-w-[85%] whitespace-pre-wrap rounded-3xl bg-muted px-5 py-3 text-base leading-7">{text}</div>
      {standalone && <p className="max-w-[85%] text-right text-sm text-muted-foreground">Searched as “{standalone}”</p>}
    </div>
  );
}

/** An answer: formatted text, then buttons to show the sources or the query behind it. */
export function AssistantMessage({
  text,
  route,
  note,
  sql,
  rows,
  sources,
}: {
  text: string;
  route: "rag" | "sql" | null;
  note: string | null;
  sql: string | null;
  rows: Record<string, unknown>[];
  sources: SearchHit[];
}) {
  const [open, setOpen] = useState<"sources" | "query" | null>(null);
  const toggle = (panel: "sources" | "query") => setOpen((current) => (current === panel ? null : panel));

  return (
    <div className="space-y-3">
      <Markdown>{text}</Markdown>
      {note && <p className="text-xs text-muted-foreground">{note}</p>}

      {(sources.length > 0 || sql) && (
        <div className="flex flex-wrap items-center gap-1">
          {sources.length > 0 && (
            <Button variant="ghost" className="text-muted-foreground" onClick={() => toggle("sources")}>
              <FileSearch />
              {sources.length} source{sources.length === 1 ? "" : "s"}
              <ChevronDown className={cn("transition-transform", open === "sources" && "rotate-180")} />
            </Button>
          )}
          {sql && (
            <Button variant="ghost" className="text-muted-foreground" onClick={() => toggle("query")}>
              <Database />
              Query · {rows.length} row{rows.length === 1 ? "" : "s"}
              <ChevronDown className={cn("transition-transform", open === "query" && "rotate-180")} />
            </Button>
          )}
          {route && (
            <span className="ml-1 text-sm text-muted-foreground">
              {route === "sql" ? "Answered from your archive’s facts" : "Answered from your documents"}
            </span>
          )}
        </div>
      )}

      {open === "sources" && <SourceList sources={sources} />}
      {open === "query" && sql && (
        <div className="space-y-2">
          <pre className="overflow-x-auto rounded-xl border bg-muted/50 p-3 font-mono text-xs leading-relaxed">{sql}</pre>
          {rows.length > 0 && (
            <pre className="max-h-72 overflow-auto rounded-xl border bg-muted/50 p-3 font-mono text-xs">
              {JSON.stringify(rows, null, 2)}
            </pre>
          )}
        </div>
      )}
    </div>
  );
}

/** The cited pages, numbered to match the [n] markers in the answer. */
function SourceList({ sources }: { sources: SearchHit[] }) {
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      {sources.map((hit, i) => (
        <div key={hit.page_id} className="rounded-xl border p-3 transition-colors hover:bg-muted/50">
          <Link href={`/documents/${hit.doc_id}`} className="flex gap-3">
            <FileThumb pageId={hit.page_id} hasImage={Boolean(hit.image_path)} className="h-14 w-11" />
            <div className="min-w-0 text-sm">
              <p className="truncate font-medium">
                <span className="text-muted-foreground">{i + 1}.</span> {hit.title ?? "Untitled"}
              </p>
              <p className="truncate text-xs text-muted-foreground">
                {hit.doc_type ?? "document"} · {formatDates(hit.date_start, hit.date_end)} · page {hit.page_no}
              </p>
              <p className="mt-1 line-clamp-2 text-xs text-muted-foreground">{hit.snippet}</p>
            </div>
          </Link>
          <div className="mt-1 pl-14">
            <PdfLink pageId={hit.page_id} pageNo={hit.page_no} filename={hit.source_filename} />
          </div>
        </div>
      ))}
    </div>
  );
}

/** Shown while the answer is being worked out. */
export function Thinking() {
  return (
    <div className="flex items-center gap-2 text-base text-muted-foreground" aria-live="polite">
      <span className="flex gap-1">
        {[0, 150, 300].map((delay) => (
          <span
            key={delay}
            className="size-1.5 animate-pulse rounded-full bg-muted-foreground"
            style={{ animationDelay: `${delay}ms` }}
          />
        ))}
      </span>
      Searching your archive…
    </div>
  );
}
