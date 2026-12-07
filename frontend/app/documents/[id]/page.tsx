import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";
import { DocumentEditor } from "@/components/document-editor";
import { PageViewer } from "@/components/page-viewer";
import { SiteHeader } from "@/components/site-header";
import { Button } from "@/components/ui/button";
import { api, type DocumentDetail, type Meta } from "@/lib/api";

export default async function DocumentPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  let document: DocumentDetail | null = null;
  try {
    document = await api<DocumentDetail>(`/api/documents/${encodeURIComponent(id)}`);
  } catch {
    document = null;
  }
  // notFound() works by throwing, so it must stay outside the try above.
  if (!document) notFound();
  const meta = await api<Meta>("/api/meta");

  return (
    <>
      <SiteHeader>
        <Button variant="ghost" size="sm" asChild className="text-muted-foreground">
          <Link href="/documents">
            <ArrowLeft /> Documents
          </Link>
        </Button>
      </SiteHeader>
      <div className="mx-auto grid w-full max-w-6xl gap-6 p-4 md:p-6 lg:grid-cols-[minmax(0,1fr)_380px]">
        <PageViewer pages={document.pages} />
        <DocumentEditor document={document} meta={meta} />
      </div>
    </>
  );
}
