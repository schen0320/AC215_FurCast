// src/pages/AnimalListPage.tsx
// Dashboard ("/", animals in care) and Animals ("/animals", any status) share this page.
// All filtering / sorting / paging is done by GET /animals.

import { useState } from "react";
import { useNavigate } from "react-router";
import { Cat, Dog, PawPrint } from "lucide-react";
import { api } from "@/api";
import type { AnimalSortKey, ListAnimalsParams, Species } from "@/api/types";
import { useApiQuery } from "@/hooks/useApiQuery";
import PageHeader from "@/components/dashboard/PageHeader";
import InfoBanner from "@/components/dashboard/InfoBanner";
import StatCard from "@/components/dashboard/StatCard";
import AnimalTable, { type SortState } from "@/components/dashboard/AnimalTable";
import { todayInChicago } from "@/lib/chicagoDate";

const PAGE_SIZE = 10;
type StatusFilter = NonNullable<ListAnimalsParams["status"]>;

interface AnimalListPageProps {
  title: string;
  showStatusFilter?: boolean;
}

export default function AnimalListPage({ title, showStatusFilter = false }: AnimalListPageProps) {
  const navigate = useNavigate();
  const [search, setSearch] = useState("");
  const [species, setSpecies] = useState<Species | null>(null);
  const [status, setStatus] = useState<StatusFilter>(showStatusFilter ? "all" : "in_care");
  const [sort, setSort] = useState<SortState>({ key: "days_in_shelter", dir: "desc" });
  const [page, setPage] = useState(1);

  const params: ListAnimalsParams = {
    status,
    species: species ?? undefined,
    q: search.trim() || undefined,
    sort: sort.key,
    order: sort.dir,
    page,
    page_size: PAGE_SIZE,
  };
  const list = useApiQuery(() => api.listAnimals(params), JSON.stringify(params));

  // Headline counts (plain totals from the list endpoint; no tiers)
  const counts = useApiQuery(
    () =>
      Promise.all([
        api.listAnimals({ status: "in_care", page_size: 1 }),
        api.listAnimals({ status: "in_care", species: "Dog", page_size: 1 }),
        api.listAnimals({ status: "in_care", species: "Cat", page_size: 1 }),
      ]).then(([all, dogs, cats]) => ({ all: all.total, dogs: dogs.total, cats: cats.total })),
    "counts"
  );

  // Clicking the active column flips direction; a new column starts descending
  function handleSort(key: AnimalSortKey) {
    setSort((s) => (s.key === key ? { key, dir: s.dir === "asc" ? "desc" : "asc" } : { key, dir: "desc" }));
    setPage(1);
  }

  const asOf = list.data?.as_of_date ?? todayInChicago();

  return (
    <main className="flex-1 overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-7xl space-y-6 px-10 py-8">
        <PageHeader
          title={title}
          date={asOf}
          search={search}
          onSearchChange={(v) => {
            setSearch(v);
            setPage(1);
          }}
        />

        <InfoBanner mockMode={api.mode === "mock"} />

        {!showStatusFilter && (
          <div className="grid grid-cols-3 gap-4">
            <StatCard icon={PawPrint} label="Animals in care" value={counts.data?.all ?? null} />
            <StatCard icon={Dog} label="Dogs in care" value={counts.data?.dogs ?? null} />
            <StatCard icon={Cat} label="Cats in care" value={counts.data?.cats ?? null} />
          </div>
        )}

        {showStatusFilter && (
          <div role="radiogroup" aria-label="Status" className="flex gap-2">
            {(["all", "in_care", "exited"] as const).map((s) => (
              <button
                key={s}
                role="radio"
                aria-checked={status === s}
                onClick={() => {
                  setStatus(s);
                  setPage(1);
                }}
                className={
                  "rounded-lg border px-4 py-2 text-sm font-medium transition " +
                  (status === s
                    ? "border-teal-500 bg-teal-50 text-teal-800"
                    : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50")
                }
              >
                {s === "all" ? "All" : s === "in_care" ? "In care" : "Exited"}
              </button>
            ))}
          </div>
        )}

        {list.error && (
          <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            Could not load animals: {list.error.message}
          </p>
        )}

        <AnimalTable
          animals={list.data?.items ?? []}
          totalCount={list.data?.total ?? 0}
          page={list.data?.page ?? page}
          pageSize={PAGE_SIZE}
          sort={sort}
          species={species}
          loading={list.loading}
          showStatus={showStatusFilter}
          onRowClick={(id) => navigate(`/animals/${id}`)}
          onSort={handleSort}
          onSpeciesChange={(s) => {
            setSpecies(s);
            setPage(1);
          }}
          onPageChange={setPage}
        />

        <p className="text-xs text-slate-400">
          Days in shelter use America/Chicago calendar days. Predictions are cached by the server and refreshed
          when days in shelter change; each value shows the day it was computed for when it differs from today.
        </p>
      </div>
    </main>
  );
}
