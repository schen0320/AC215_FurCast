import { useState } from "react";
import { useSearchParams } from "react-router";
import { CircleCheck, PawPrint } from "lucide-react";
import type { AnimalSortKey, ListAnimalsParams } from "@/types/api";
import { getDashboardSummary, listAnimals } from "@/services/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import PageHeader from "@/components/dashboard/PageHeader";
import InfoBanner from "@/components/dashboard/InfoBanner";
import StatCard from "@/components/dashboard/StatCard";
import AnimalTable, { type BreedAgeFilter, type SortState } from "@/components/dashboard/AnimalTable";
import AnimalDetailPanel from "@/components/detail/AnimalDetailPanel";
import AboutPredictionsDialog from "@/components/dashboard/AboutPredictionsDialog";
import { formatTimestamp } from "@/lib/format";
import { todayInChicago } from "@/lib/chicagoDate";

const PAGE_SIZE = 6;

export default function DashboardPage() {
  // ?animal=<id> reopens the detail panel (e.g. when coming back from the Edit profile page)
  const [searchParams] = useSearchParams();
  const [selectedId, setSelectedId] = useState<string | null>(() => searchParams.get("animal"));
  const [search, setSearch] = useState("");
  const [breedAge, setBreedAge] = useState<BreedAgeFilter>({ species: [], ageGroups: [] });
  const [sort, setSort] = useState<SortState | null>(null);
  const [page, setPage] = useState(1);
  const [aboutOpen, setAboutOpen] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0); // bump after changes in the detail panel

  const params: ListAnimalsParams = {
    status: "in_care",
    search: search.trim() || undefined,
    species: breedAge.species,
    ageGroup: breedAge.ageGroups,
    sort: sort?.key,
    order: sort?.dir,
    page,
    pageSize: PAGE_SIZE,
  };
  const list = useApiQuery(() => listAnimals(params), JSON.stringify(params) + refreshKey);
  const summary = useApiQuery(getDashboardSummary, `summary-${refreshKey}`);

  // ================= Event handlers =================
  // Changing filters / search / sort returns to page 1, otherwise we could land on an empty page

  function handleSearch(value: string) {
    setSearch(value);
    setPage(1);
  }

  function handleBreedAge(next: BreedAgeFilter) {
    setBreedAge(next);
    setPage(1);
  }

  // Clicking the same column cycles asc → desc → off (off = the server's default: days in shelter, descending)
  function handleSort(key: AnimalSortKey) {
    setSort((current) => {
      if (!current || current.key !== key) return { key, dir: "asc" };
      if (current.dir === "asc") return { key, dir: "desc" };
      return null;
    });
    setPage(1);
  }

  const s = summary.data;

  return (
    <>
      <main className="flex-1 overflow-y-auto px-10 py-10">
        <div className="mx-auto flex max-w-5xl flex-col gap-6">
          <PageHeader title="Today's Priorities" date={s?.date ?? todayInChicago()} search={search} onSearchChange={handleSearch} />

          <InfoBanner
            animalCount={list.data?.total ?? null}
            suggestionCount={list.data?.openSuggestionCount ?? null}
            onAboutClick={() => setAboutOpen(true)}
          />

          <div className="grid grid-cols-2 gap-4">
            <StatCard icon={PawPrint} label="Animals available for adoption" value={s?.availableForAdoption ?? null} />
            <StatCard icon={CircleCheck} label="Suggestions acted on this week" value={s?.suggestionsActedThisWeek ?? null} />
          </div>
          {summary.error && (
            <p role="alert" className="-mt-3 text-sm text-red-600">
              Could not load the summary: {summary.error.message}{" "}
              <button onClick={summary.reload} className="underline">
                Retry
              </button>
            </p>
          )}

          <AnimalTable
            animals={list.data?.items ?? []}
            totalCount={list.data?.total ?? 0}
            page={list.data?.page ?? page}
            pageCount={list.data?.pageCount ?? 1}
            pageSize={PAGE_SIZE}
            selectedId={selectedId}
            sort={sort}
            breedAge={breedAge}
            loading={list.loading}
            error={list.error?.message ?? null}
            onRetry={list.reload}
            onRowClick={setSelectedId}
            onSort={handleSort}
            onBreedAgeChange={handleBreedAge}
            onPageChange={setPage}
          />

          {s && (
            <p className="text-sm text-slate-400">
              Models: {s.models.map((m) => `${m.model} (${m.modelVersion})`).join(" · ")}.{" "}
              {s.latestPredictionAt ? `Latest prediction computed ${formatTimestamp(s.latestPredictionAt)}.` : "No predictions computed yet."}
            </p>
          )}
        </div>
      </main>

      {selectedId && (
        <AnimalDetailPanel
          animalId={selectedId}
          onClose={() => setSelectedId(null)}
          onChanged={() => setRefreshKey((k) => k + 1)}
        />
      )}

      {aboutOpen && <AboutPredictionsDialog onClose={() => setAboutOpen(false)} />}
    </>
  );
}
