import Link from "next/link";
import { Suspense } from "react";
import { DocumentFilters } from "@/components/document-filters";
import { FileThumb } from "@/components/file-thumb";
import { SiteHeader } from "@/components/site-header";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, formatDates, formatMoney, type DocumentRow, type Stats } from "@/lib/api";

interface Props {
  searchParams: Promise<{ type?: string; year?: string; sort?: string; has_amount?: string }>;
}

export default async function DocumentsPage({ searchParams }: Props) {
  const filters = await searchParams;
  const query = new URLSearchParams({ limit: "300", sort: filters.sort ?? "date" });
  if (filters.type) query.set("doc_type", filters.type);
  if (filters.year) query.set("year", filters.year);
  if (filters.has_amount) query.set("has_amount", filters.has_amount);

  const [{ documents, total }, stats] = await Promise.all([
    api<{ total: number; documents: DocumentRow[] }>(`/api/documents?${query}`),
    api<Stats>("/api/stats"),
  ]);

  return (
    <>
      <SiteHeader />
      <div className="mx-auto w-full max-w-6xl space-y-4 p-4 md:p-6">
        <div className="flex items-baseline justify-between gap-4">
          <h1 className="text-3xl font-extrabold tracking-tight text-foreground">
            Documents
          </h1>
          <span className="text-sm text-muted-foreground">
            {documents.length < total ? `${documents.length} of ${total}` : total} shown
          </span>
        </div>
        <Suspense>
          <DocumentFilters types={stats.doc_types} years={stats.years} />
        </Suspense>

        <div className="overflow-hidden rounded-xl border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Document</TableHead>
                <TableHead className="w-32">Type</TableHead>
                <TableHead className="w-44">Date</TableHead>
                <TableHead className="w-32 text-right">Amount</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {documents.map((doc) => (
                <TableRow key={doc.doc_id}>
                  <TableCell className="max-w-0">
                    <Link href={`/documents/${doc.doc_id}`} className="flex items-center gap-3">
                      <FileThumb pageId={doc.first_page_id} hasImage={Boolean(doc.first_page_id)} className="h-12 w-9" />
                      <span className="min-w-0">
                        <span className="block truncate font-medium">{doc.title ?? "Not extracted yet"}</span>
                        <span className="block truncate text-xs text-muted-foreground">
                          {doc.tags ?? doc.caption ?? ""}
                          {doc.page_count > 1 && ` · ${doc.page_count} pages`}
                        </span>
                      </span>
                    </Link>
                  </TableCell>
                  <TableCell>{doc.doc_type && <Badge variant="secondary">{doc.doc_type}</Badge>}</TableCell>
                  <TableCell className="text-muted-foreground tabular-nums">
                    {formatDates(doc.date_start, doc.date_end)}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {doc.amount !== null && (
                      <>
                        <span>{formatMoney(doc.amount)}</span>
                        <span className="block text-xs text-muted-foreground">{doc.kind}</span>
                      </>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </div>
    </>
  );
}
