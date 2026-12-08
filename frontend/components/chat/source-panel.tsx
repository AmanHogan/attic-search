"use client";

import { ArrowUpRight, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { PageViewer } from "@/components/page-viewer";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { api, formatDates, type DocumentDetail, type SearchHit } from "@/lib/api";

/**
 * The side panel that opens when you click a citation or a source: the cited page of the
 * document, beside the chat, so you can check the answer without leaving it.
 */
export function SourcePanel({ source, onClose }: { source: SearchHit; onClose: () => void }) {
  const [loaded, setLoaded] = useState<{ docId: string; doc: DocumentDetail | null; error: string | null }>();

  useEffect(() => {
    let live = true;
    api<DocumentDetail>(`/api/documents/${source.doc_id}`)
      .then((doc) => live && setLoaded({ docId: source.doc_id, doc, error: null }))
      .catch((e) => live && setLoaded({ docId: source.doc_id, doc: null, error: e instanceof Error ? e.message : String(e) }));
    return () => {
      live = false;
    };
  }, [source.doc_id]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  // A finished load for an earlier source doesn't count while the new one is loading.
  const current = loaded?.docId === source.doc_id ? loaded : undefined;

  return (
    <aside
      aria-label="Source"
      className="absolute inset-0 z-20 flex flex-col bg-background md:static md:z-auto md:w-[45%] md:max-w-3xl md:shrink-0 md:border-l"
    >
      <div className="flex items-start gap-3 border-b px-5 py-4">
        <div className="min-w-0 flex-1">
          <p className="truncate text-base font-semibold">{source.title ?? "Untitled"}</p>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-muted-foreground">
            <span>
              {source.doc_type ?? "document"} · {formatDates(source.date_start, source.date_end)} · page {source.page_no}
            </span>
            {source.verdict === "related" && <Badge variant="outline">Related</Badge>}
          </p>
        </div>
        <Button variant="ghost" size="icon" asChild aria-label="Open the full document">
          <Link href={`/documents/${source.doc_id}`}>
            <ArrowUpRight />
          </Link>
        </Button>
        <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close">
          <X />
        </Button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto p-5">
        {!current && <p className="text-sm text-muted-foreground">Loading…</p>}
        {current?.error && <p className="text-sm text-destructive">Couldn’t load this document: {current.error}</p>}
        {current?.doc && (
          // Keyed so a different citation in the same document reopens at its own page.
          <PageViewer key={source.page_id} pages={current.doc.pages} initialPageNo={source.page_no} />
        )}
      </div>
    </aside>
  );
}
