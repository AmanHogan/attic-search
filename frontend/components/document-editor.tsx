"use client";

import { Pencil, Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import { Textarea } from "@/components/ui/textarea";
import { api, formatMoney, type Amount, type DocumentDetail, type Meta } from "@/lib/api";

/** Radix Select can't hold an empty value, so "no choice" is this stand-in. */
const NONE = "none";

/**
 * Shows a document's extracted facts and lets you correct them.
 *
 * Extraction is a local model's best guess, so every field here is editable;
 * saving also re-queues the document for indexing so search stays in step.
 */
export function DocumentEditor({ document, meta }: { document: DocumentDetail; meta: Meta }) {
  const router = useRouter();
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({
    title: document.title ?? "",
    doc_type: document.doc_type ?? "",
    date_start: document.date_start ?? "",
    date_end: document.date_end ?? "",
    summary: document.summary ?? "",
    caption: document.caption ?? "",
    sensitive: Boolean(document.sensitive),
    tags: document.tags.join(", "),
    people: document.people.join(", "),
  });
  const [money, setMoney] = useState<Amount>(
    document.amount ?? {
      kind: "receipt",
      party: null,
      date: null,
      amount: null,
      odometer: null,
      service: null,
      category: null,
    },
  );
  const [hasMoney, setHasMoney] = useState(document.amount !== null);

  async function save() {
    setSaving(true);
    try {
      await api(`/api/documents/${document.doc_id}`, {
        method: "PATCH",
        body: JSON.stringify({
          title: form.title || null,
          doc_type: form.doc_type || null,
          date_start: form.date_start || null,
          date_end: form.date_end || form.date_start || null,
          summary: form.summary || null,
          caption: form.caption || null,
          sensitive: form.sensitive,
          tags: form.tags.split(",").map((t) => t.trim()).filter(Boolean),
          people: form.people.split(",").map((p) => p.trim()).filter(Boolean),
        }),
      });
      if (hasMoney) {
        await api(`/api/documents/${document.doc_id}/amount`, {
          method: "PUT",
          body: JSON.stringify({ ...money, amount: money.amount === null ? null : Number(money.amount) }),
        });
      } else if (document.amount) {
        await api(`/api/documents/${document.doc_id}/amount`, { method: "DELETE" });
      }
      setEditing(false);
      toast.success("Saved");
      router.refresh();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  }

  async function remove() {
    try {
      await api(`/api/documents/${document.doc_id}`, { method: "DELETE" });
      router.push("/documents");
      router.refresh();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : String(e));
    }
  }

  if (!editing) {
    const written = document.date_start
      ? document.date_start === document.date_end
        ? document.date_start
        : `${document.date_start} → ${document.date_end}`
      : null;
    return (
      <Card className="h-fit">
        <CardHeader className="flex flex-row items-start justify-between gap-3">
          <CardTitle className="text-lg leading-tight">{document.title ?? "Not extracted yet"}</CardTitle>
          <Button variant="outline" size="sm" onClick={() => setEditing(true)}>
            <Pencil /> Edit
          </Button>
        </CardHeader>
        <CardContent className="space-y-4">
          <dl className="space-y-2 text-sm">
            <Row label="Type" value={document.doc_type} />
            <Row label="Written" value={written} />
            {document.amount && (
              <>
                <Row label={document.amount.kind} value={formatMoney(document.amount.amount)} />
                <Row label="Party" value={document.amount.party} />
                <Row label="Category" value={document.amount.category} />
                <Row label="Service" value={document.amount.service} />
                <Row label="Odometer" value={document.amount.odometer?.toLocaleString()} />
              </>
            )}
            <Row label="People" value={document.people.join(", ")} />
            {document.sensitive ? <Row label="Sensitive" value="yes" /> : null}
          </dl>

          {document.tags.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {document.tags.map((tag) => (
                <Badge key={tag} variant="secondary" className="font-normal">
                  {tag}
                </Badge>
              ))}
            </div>
          )}

          {(document.summary || document.caption) && <Separator />}
          {document.summary && <p className="text-sm leading-relaxed">{document.summary}</p>}
          {document.caption && <p className="text-sm italic leading-relaxed text-muted-foreground">{document.caption}</p>}

          <Separator />
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button variant="ghost" size="sm" className="text-destructive hover:text-destructive">
                <Trash2 /> Delete document
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Delete this document?</AlertDialogTitle>
                <AlertDialogDescription>
                  “{document.title ?? "This document"}” is removed from the archive. The original file is kept on disk.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Cancel</AlertDialogCancel>
                <AlertDialogAction variant="destructive" onClick={() => void remove()}>
                  Delete
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card className="h-fit">
      <CardHeader>
        <CardTitle className="text-base">Correct this document</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <Field label="Title" id="title">
          <Input id="title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
        </Field>

        <Field label="Type" id="doc_type">
          <Choice
            id="doc_type"
            value={form.doc_type}
            options={meta.doc_types}
            onChange={(v) => setForm({ ...form, doc_type: v })}
          />
        </Field>

        <div className="grid grid-cols-2 gap-3">
          <Field label="Date from" id="date_start">
            <Input
              id="date_start"
              type="date"
              value={form.date_start}
              onChange={(e) => setForm({ ...form, date_start: e.target.value })}
            />
          </Field>
          <Field label="Date to" id="date_end">
            <Input
              id="date_end"
              type="date"
              value={form.date_end}
              onChange={(e) => setForm({ ...form, date_end: e.target.value })}
            />
          </Field>
        </div>

        <Field label="Tags (comma separated)" id="tags">
          <Input id="tags" value={form.tags} onChange={(e) => setForm({ ...form, tags: e.target.value })} />
        </Field>

        <Field label="People (comma separated)" id="people">
          <Input id="people" value={form.people} onChange={(e) => setForm({ ...form, people: e.target.value })} />
        </Field>

        <Field label="Summary" id="summary">
          <Textarea
            id="summary"
            rows={3}
            value={form.summary}
            onChange={(e) => setForm({ ...form, summary: e.target.value })}
          />
        </Field>

        <div className="flex items-center gap-2">
          <Checkbox
            id="sensitive"
            checked={form.sensitive}
            onCheckedChange={(checked) => setForm({ ...form, sensitive: checked === true })}
          />
          <Label htmlFor="sensitive" className="font-normal">
            Sensitive (kept out of answers by default)
          </Label>
        </div>

        <Separator />

        <div className="flex items-center gap-2">
          <Checkbox id="money" checked={hasMoney} onCheckedChange={(checked) => setHasMoney(checked === true)} />
          <Label htmlFor="money">This document involves money</Label>
        </div>

        {hasMoney && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <Field label="Kind" id="kind">
                <Choice
                  id="kind"
                  value={money.kind}
                  options={meta.amount_kinds}
                  allowNone={false}
                  onChange={(v) => setMoney({ ...money, kind: v as Amount["kind"] })}
                />
              </Field>
              <Field label="Amount ($)" id="amount">
                <Input
                  id="amount"
                  type="number"
                  step="0.01"
                  value={money.amount ?? ""}
                  onChange={(e) => setMoney({ ...money, amount: e.target.value === "" ? null : Number(e.target.value) })}
                />
              </Field>
            </div>

            <Field label="Party (who was paid, or who paid you)" id="party">
              <Input
                id="party"
                value={money.party ?? ""}
                onChange={(e) => setMoney({ ...money, party: e.target.value || null })}
              />
            </Field>

            <div className="grid grid-cols-2 gap-3">
              <Field label="Category" id="category">
                <Choice
                  id="category"
                  value={money.category ?? ""}
                  options={meta.categories}
                  onChange={(v) => setMoney({ ...money, category: v || null })}
                />
              </Field>
              <Field label="Date" id="money_date">
                <Input
                  id="money_date"
                  type="date"
                  value={money.date ?? ""}
                  onChange={(e) => setMoney({ ...money, date: e.target.value || null })}
                />
              </Field>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <Field label="Vehicle service" id="service">
                <Choice
                  id="service"
                  value={money.service ?? ""}
                  options={meta.services}
                  onChange={(v) => setMoney({ ...money, service: v || null })}
                />
              </Field>
              <Field label="Odometer" id="odometer">
                <Input
                  id="odometer"
                  type="number"
                  value={money.odometer ?? ""}
                  onChange={(e) =>
                    setMoney({ ...money, odometer: e.target.value === "" ? null : Number(e.target.value) })
                  }
                />
              </Field>
            </div>
          </div>
        )}

        <Separator />
        <div className="flex gap-2">
          <Button onClick={() => void save()} disabled={saving}>
            {saving ? "Saving…" : "Save"}
          </Button>
          <Button variant="outline" onClick={() => setEditing(false)}>
            Cancel
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

function Field({ label, id, children }: { label: string; id: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id} className="text-xs text-muted-foreground">
        {label}
      </Label>
      {children}
    </div>
  );
}

/** A select over fixed values; "" means no value (shown as "None") unless `allowNone` is false. */
function Choice({
  id,
  value,
  options,
  onChange,
  allowNone = true,
}: {
  id: string;
  value: string;
  options: readonly string[];
  onChange: (value: string) => void;
  allowNone?: boolean;
}) {
  return (
    <Select value={value || NONE} onValueChange={(v) => onChange(v === NONE ? "" : v)}>
      <SelectTrigger id={id} className="w-full">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {allowNone && <SelectItem value={NONE}>None</SelectItem>}
        {options.map((o) => (
          <SelectItem key={o} value={o}>
            {o}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

function Row({ label, value }: { label: string; value: string | number | null | undefined }) {
  if (!value) return null;
  return (
    <div className="flex gap-3">
      <dt className="w-24 shrink-0 text-muted-foreground capitalize">{label}</dt>
      <dd className="min-w-0 flex-1">{value}</dd>
    </div>
  );
}
