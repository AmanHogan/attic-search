/** The large heading at the top of a main page (new chat, search), with an optional subtitle. */
export function PageHero({ title, subtitle }: { title: string; subtitle?: string }) {
  return (
    <div className="space-y-2 text-center">
      <h1 className="text-4xl font-extrabold tracking-tight text-foreground">{title}</h1>
      {subtitle && <p className="text-base text-muted-foreground">{subtitle}</p>}
    </div>
  );
}
