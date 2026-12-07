import { Separator } from "@/components/ui/separator";
import { SidebarTrigger } from "@/components/ui/sidebar";
import { cn } from "@/lib/utils";

/** Top bar of a page: a title, optional actions on the right, and the sidebar opener on phones. */
export function SiteHeader({ title, children }: { title?: React.ReactNode; children?: React.ReactNode }) {
  return (
    <header
      className={cn(
        "sticky top-0 z-10 flex h-14 shrink-0 items-center gap-2 px-4",
        // With no title the bar is invisible, so the page's background shows through; with nothing
        // in it at all, it only exists on phones (to open the sidebar) and takes no space on a desktop.
        title && "border-b bg-background/70 backdrop-blur",
        !title && !children && "md:hidden",
      )}
    >
      {/* On a phone the sidebar is a slide-in panel, so it needs an opener here; on a desktop it has its own. */}
      <SidebarTrigger className="md:hidden" />
      {title && (
        <>
          <Separator orientation="vertical" className="mx-1 data-[orientation=vertical]:h-5 md:hidden" />
          <div className="min-w-0 flex-1 truncate text-base font-medium">{title}</div>
        </>
      )}
      {children && <div className={cn("flex items-center gap-2", title && "ml-auto")}>{children}</div>}
    </header>
  );
}
