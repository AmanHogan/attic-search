import { ExternalLink } from "lucide-react";

/** Opens the original PDF at a page in a new tab; renders nothing for other file types. */
export function PdfLink({ pageId, pageNo, filename }: { pageId: string; pageNo: number; filename: string }) {
  if (!filename.toLowerCase().endsWith(".pdf")) return null;
  return (
    <a
      href={`/api/pages/${pageId}/pdf`}
      target="_blank"
      rel="noreferrer"
      className="inline-flex items-center gap-1 text-xs text-muted-foreground underline-offset-4 hover:text-foreground hover:underline"
    >
      Open PDF at page {pageNo} <ExternalLink className="size-3" />
    </a>
  );
}
