"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const ALL = "all";

/** Type, year, and sort pickers for the documents list; each choice updates the URL. */
export function DocumentFilters({
  types,
  years,
}: {
  types: { doc_type: string; n: number }[];
  years: { year: string; n: number }[];
}) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();

  function set(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (value === ALL) next.delete(key);
    else next.set(key, value);
    router.push(`${pathname}?${next}`);
  }

  return (
    <div className="flex flex-wrap gap-2">
      <Select value={params.get("type") ?? ALL} onValueChange={(v) => set("type", v)}>
        <SelectTrigger className="w-44" aria-label="Type">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={ALL}>All types</SelectItem>
          {types.map((t) => (
            <SelectItem key={t.doc_type} value={t.doc_type}>
              {t.doc_type} ({t.n})
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <Select value={params.get("year") ?? ALL} onValueChange={(v) => set("year", v)}>
        <SelectTrigger className="w-36" aria-label="Year">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={ALL}>All years</SelectItem>
          {years.map((y) => (
            <SelectItem key={y.year} value={y.year}>
              {y.year} ({y.n})
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <Select value={params.get("sort") ?? "date"} onValueChange={(v) => set("sort", v)}>
        <SelectTrigger className="w-40" aria-label="Sort">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="date">Sort by date</SelectItem>
          <SelectItem value="title">Sort by title</SelectItem>
          <SelectItem value="amount">Sort by amount</SelectItem>
        </SelectContent>
      </Select>
    </div>
  );
}
