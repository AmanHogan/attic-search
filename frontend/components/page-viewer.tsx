"use client";

import { ExternalLink, FileText, Image as ImageIcon, Type } from "lucide-react";
import { useState } from "react";
import { FileThumb } from "@/components/file-thumb";
import { Button } from "@/components/ui/button";
import type { Page } from "@/lib/api";
import { cn } from "@/lib/utils";

/**
 * A document's pages: the image or its text, with thumbnails when there are several.
 * `initialPageNo` opens it at that page (e.g. the page an answer cited).
 */
export function PageViewer({ pages, initialPageNo }: { pages: Page[]; initialPageNo?: number }) {
  const [index, setIndex] = useState(() => Math.max(0, pages.findIndex((p) => p.page_no === initialPageNo)));
  const [showText, setShowText] = useState(false);
  const page = pages[index];

  if (!page) return <p className="text-sm text-muted-foreground">This document has no pages.</p>;

  // A page with no image (Word file, code, a long PDF's later pages) can only show its text.
  const hasImage = Boolean(page.has_image);
  const text = !hasImage || showText;
  const isPdf = page.source_filename.toLowerCase().endsWith(".pdf");

  return (
    <div className="min-w-0 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="min-w-0 truncate text-xs text-muted-foreground">
          Page {page.page_no} of {pages.length} · {page.source_filename}
          {page.confidence !== null && hasImage && ` · OCR ${(page.confidence * 100).toFixed(0)}%`}
        </p>
        <div className="flex gap-2">
          {!hasImage && isPdf && (
            <Button variant="outline" size="sm" asChild>
              <a href={`/api/pages/${page.page_id}/pdf`} target="_blank" rel="noreferrer">
                Open PDF at page {page.page_no} <ExternalLink />
              </a>
            </Button>
          )}
          {hasImage && (
            <Button variant="outline" size="sm" onClick={() => setShowText((v) => !v)}>
              {showText ? <ImageIcon /> : <Type />}
              {showText ? "Show image" : "Show text"}
            </Button>
          )}
        </div>
      </div>

      {!hasImage && !isPdf && (
        <div className="flex items-center gap-3 rounded-xl border bg-muted/40 px-4 py-3 text-xs text-muted-foreground">
          <FileText className="size-5 shrink-0" strokeWidth={1.5} />
          <span>
            No image of this page is stored for <span className="text-foreground">{page.source_filename}</span>.
            Showing the text read from it.
          </span>
        </div>
      )}

      {text ? (
        <pre className="max-h-[75vh] overflow-auto rounded-xl border bg-muted/30 p-4 font-mono text-xs leading-relaxed whitespace-pre-wrap">
          {page.text || "(no text)"}
        </pre>
      ) : (
        <a href={`/api/pages/${page.page_id}/image`} target="_blank" rel="noreferrer">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={`/api/pages/${page.page_id}/image`}
            alt={`Page ${page.page_no}`}
            className="max-h-[75vh] w-full rounded-xl border bg-muted/30 object-contain"
          />
        </a>
      )}

      {pages.length > 1 && (
        <div className="flex gap-2 overflow-x-auto pb-1">
          {pages.map((p, i) => (
            <button
              key={p.page_id}
              onClick={() => setIndex(i)}
              aria-label={`Page ${p.page_no}`}
              className={cn(
                "relative shrink-0 rounded-md ring-offset-2 ring-offset-background transition",
                i === index ? "ring-2 ring-ring" : "opacity-60 hover:opacity-100",
              )}
            >
              <FileThumb pageId={p.page_id} hasImage={Boolean(p.has_image)} className="h-20 w-16" />
              {!p.has_image && (
                <span className="absolute inset-x-0 bottom-1 text-center text-[10px] text-muted-foreground">
                  {p.page_no}
                </span>
              )}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
