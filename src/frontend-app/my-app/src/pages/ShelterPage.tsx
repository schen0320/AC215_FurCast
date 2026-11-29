// src/pages/ShelterPage.tsx — Shelter Profile (plan v2.1 §1.5): GET/PUT /shelter
// Single shelter; no accounts or permissions.

import { useState } from "react";
import { LoaderCircle, Save } from "lucide-react";
import type { Shelter, ShelterUpdate } from "@/types/api";
import { ApiError, getShelter, putShelter } from "@/services/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import { formatTimestamp } from "@/lib/format";
import { Field, inputClass } from "@/components/intake/formFields";

type FormKey = keyof ShelterUpdate;
const FIELDS: { key: FormKey; label: string; multiline?: boolean; type?: string; placeholder?: string }[] = [
  { key: "name", label: "Shelter name *", placeholder: "e.g. Riverside Shelter" },
  { key: "address", label: "Address", multiline: true },
  { key: "phone", label: "Phone", type: "tel" },
  { key: "email", label: "Email", type: "email" },
  { key: "openingHours", label: "Opening hours", multiline: true, placeholder: "e.g. Tue–Sun 11:00–18:00" },
  { key: "website", label: "Website", type: "url", placeholder: "https://…" },
  { key: "description", label: "About the shelter", multiline: true },
];

function toForm(s: Shelter): Record<FormKey, string> {
  return Object.fromEntries(FIELDS.map((f) => [f.key, s[f.key] ?? ""])) as Record<FormKey, string>;
}

export default function ShelterPage() {
  const q = useApiQuery(getShelter, "shelter");

  return (
    <main className="flex-1 overflow-y-auto px-10 py-10">
      <div className="mx-auto flex max-w-3xl flex-col gap-6">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-slate-900">Shelter Profile</h1>
          <p className="mt-1 text-slate-500">Contact details and information shown with your animals' profiles.</p>
        </div>

        {q.error ? (
          <p role="alert" className="text-sm text-red-600">
            Could not load the shelter profile: {q.error.message}{" "}
            <button onClick={q.reload} className="underline">
              Retry
            </button>
          </p>
        ) : !q.data ? (
          <p className="flex items-center gap-2 text-sm text-slate-500">
            <LoaderCircle className="size-4 animate-spin" /> Loading…
          </p>
        ) : (
          <ShelterForm key={q.data.updatedAt ?? "new"} shelter={q.data} onSaved={q.setData} />
        )}

        <section className="rounded-xl border border-slate-200 bg-slate-50 p-5">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-700">Data used by the prediction models</h2>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-600">
            <li>
              Adoption in the next 30 days and remaining stay are trained on <strong>Austin Animal Center</strong> (Austin, Texas,
              US) records.
            </li>
            <li>
              The photo score is trained on <strong>PetFinder.my</strong> (Malaysia) listing photos; breed identification on the
              Oxford-IIIT Pet dataset.
            </li>
            <li>For animals at other shelters, predictions may be less accurate, because intake practices and adopters differ.</li>
          </ul>
        </section>
      </div>
    </main>
  );
}

function ShelterForm({ shelter, onSaved }: { shelter: Shelter; onSaved: (s: Shelter) => void }) {
  const [form, setForm] = useState<Record<FormKey, string>>(() => toForm(shelter));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<string[]>([]);
  const isEmpty = FIELDS.every((f) => !shelter[f.key]);
  const dirty = FIELDS.some((f) => form[f.key] !== (shelter[f.key] ?? ""));

  async function handleSave() {
    setSaving(true);
    setError(null);
    setFieldErrors([]);
    try {
      const body = Object.fromEntries(FIELDS.map((f) => [f.key, form[f.key].trim() === "" ? null : form[f.key].trim()])) as ShelterUpdate;
      const saved = await putShelter({ ...body, name: form.name.trim() });
      onSaved(saved);
    } catch (e) {
      if (e instanceof ApiError) setFieldErrors(e.fields);
      setError(e instanceof Error ? e.message : "Could not save.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <form
      className="rounded-xl border border-slate-200 bg-white p-6"
      onSubmit={(e) => {
        e.preventDefault();
        void handleSave();
      }}
    >
      {isEmpty && (
        <p className="mb-4 rounded-lg bg-teal-50 px-4 py-3 text-sm text-teal-900">No shelter details yet. Add your contact information below.</p>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        {FIELDS.map((f) => (
          <div key={f.key} className={f.multiline ? "sm:col-span-2" : ""}>
            <Field label={f.label} error={fieldErrors.includes(f.key) ? `Check ${f.label.replace(" *", "").toLowerCase()}.` : undefined}>
              {f.multiline ? (
                <textarea rows={f.key === "description" ? 4 : 2} value={form[f.key]} maxLength={1000} placeholder={f.placeholder} onChange={(e) => setForm({ ...form, [f.key]: e.target.value })} className={inputClass + " resize-y"} />
              ) : (
                <input type={f.type ?? "text"} value={form[f.key]} maxLength={f.key === "name" ? 100 : 1000} placeholder={f.placeholder} onChange={(e) => setForm({ ...form, [f.key]: e.target.value })} className={inputClass} />
              )}
            </Field>
          </div>
        ))}
      </div>
      <div className="mt-5 flex items-center gap-3">
        <button type="submit" disabled={saving || !dirty || !form.name.trim()} className="inline-flex items-center gap-2 rounded-lg bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700 disabled:cursor-not-allowed disabled:bg-slate-300">
          {saving ? <LoaderCircle className="size-4 animate-spin" /> : <Save className="size-4" />}
          {saving ? "Saving…" : "Save"}
        </button>
        <button type="button" disabled={saving || !dirty} onClick={() => setForm(toForm(shelter))} className="text-sm text-slate-500 underline underline-offset-2 disabled:opacity-40">
          Discard changes
        </button>
        <span className="text-xs text-slate-400">
          {shelter.updatedAt ? `Last saved ${formatTimestamp(shelter.updatedAt)}` : ""}
        </span>
      </div>
      {error && (
        <p role="alert" className="mt-3 text-sm text-red-600">
          {error}
          {fieldErrors.length > 0 && ` (${fieldErrors.join(", ")})`}
        </p>
      )}
      {!form.name.trim() && <p className="mt-2 text-xs text-slate-500">A shelter name is required.</p>}
    </form>
  );
}
