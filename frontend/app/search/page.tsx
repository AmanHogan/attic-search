import { ArrowUp } from "lucide-react";
import Link from "next/link";
import { FileThumb } from "@/components/file-thumb";
import { PageGlow } from "@/components/page-glow";
import { PageHero } from "@/components/page-hero";
import { PdfLink } from "@/components/pdf-link";
import { SiteHeader } from "@/components/site-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, formatDates, type SearchHit } from "@/lib/api";
import { cn } from "@/lib/utils";

const EXAMPLES = ["oil change", "scholarship", "Van Vleet", "transcript"];

interface Props {
  searchParams: Promise<{ q?: string }>;
}

export default async function SearchPage({ searchParams }: Props) {
  const { q } = await searchParams;
  const hits = q ? (await api<{ hits: SearchHit[] }>(`/api/search?q=${encodeURIComponent(q)}`)).hits : [];

  return (
    <div className="relative isolate flex min-h-svh flex-col overflow-clip">
      <PageGlow />
      <SiteHeader />
      {/* With no query the search box sits in the middle of the page, like a new chat. */}
      <div
        className={cn(
          "mx-auto w-full max-w-3xl space-y-6 px-4",
          q ? "pt-10 pb-10" : "flex flex-1 flex-col justify-center pb-[8vh]",
        )}
      >
        <PageHero
          title="Search your archive"
          subtitle="Matches exact words and meaning, so “contacts” also finds a page about a contact lens."
        />

        {/* Styled like the chat's message box, so the two pages feel the same. */}
        <form className="relative rounded-3xl border bg-background/85 shadow-sm backdrop-blur transition-colors focus-within:border-ring">
          <Input
            name="q"
            defaultValue={q ?? ""}
            placeholder="oil change, scholarship, grandma…"
            autoFocus={!q}
            className="h-16 rounded-3xl border-0 bg-transparent px-5 pr-16 text-base shadow-none focus-visible:ring-0 md:text-base dark:bg-transparent"
          />
          <Button type="submit" size="icon-lg" className="absolute top-3 right-3 rounded-full [&_svg]:size-5" aria-label="Search">
            <ArrowUp />
          </Button>
        </form>

        {!q && (
          <div className="flex flex-wrap justify-center gap-2">
            {EXAMPLES.map((example) => (
              <Button key={example} variant="outline" size="lg" asChild className="rounded-full bg-background/60 px-4 font-normal backdrop-blur">
                <Link href={`/search?q=${encodeURIComponent(example)}`}>{example}</Link>
              </Button>
            ))}
          </div>
        )}

        {q && hits.length === 0 && <p className="text-center text-muted-foreground">No matches for “{q}”.</p>}

        {hits.length > 0 && (
          <div className="space-y-3 pt-2">
            {hits.map((hit) => (
              <div key={hit.page_id} className="rounded-xl border bg-background/70 p-4 backdrop-blur transition-colors hover:bg-muted/40">
                <Link href={`/documents/${hit.doc_id}`} className="flex gap-4">
                  <FileThumb pageId={hit.page_id} hasImage={Boolean(hit.image_path)} className="h-24 w-[4.5rem]" />
                  <div className="min-w-0 space-y-1">
                    <div className="flex items-start gap-2">
                      <p className="font-medium">{hit.title ?? "Untitled"}</p>
                      <Badge variant="outline" className="shrink-0">
                        {hit.matched_by}
                      </Badge>
                    </div>
                    <p className="text-sm text-muted-foreground">
                      {hit.doc_type ?? "document"} · {formatDates(hit.date_start, hit.date_end)} · page {hit.page_no}
                    </p>
                    <p className="line-clamp-3 text-sm text-muted-foreground">{hit.snippet}</p>
                  </div>
                </Link>
                <div className="mt-2 pl-[5.5rem]">
                  <PdfLink pageId={hit.page_id} pageNo={hit.page_no} filename={hit.source_filename} />
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
