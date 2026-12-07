import { FileText } from "lucide-react";
import { cn } from "@/lib/utils";

/** A page thumbnail, or a file icon for a page with no image (Word files, code, long PDFs). */
export function FileThumb({ pageId, hasImage, className }: { pageId: string | null; hasImage: boolean; className?: string }) {
  if (pageId && hasImage) {
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={`/api/pages/${pageId}/thumb`}
        alt=""
        className={cn("shrink-0 rounded-md border bg-muted object-cover", className)}
      />
    );
  }
  return (
    <span className={cn("flex shrink-0 items-center justify-center rounded-md border bg-muted text-muted-foreground", className)}>
      <FileText className="size-1/2" strokeWidth={1.5} />
    </span>
  );
}
