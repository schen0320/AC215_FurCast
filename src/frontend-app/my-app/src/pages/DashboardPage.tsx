import { useState } from "react";
import { useSearchParams } from "react-router";
import { CircleCheck, PawPrint, X } from "lucide-react";
import type { AnimalSortKey, ListAnimalsParams, PredictionStatus } from "@/types/api";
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

const STATUS_LABELS: Record<PredictionStatus, string> = {
  ok: "Predictions available",
  model_error: "Model error",
  outside_model_window: "Outside model range (over 60 days)",
  no_photo: "No photo",
  not_available: "Not available",
};
const PREDICTION_STATUSES = Object.keys(STATUS_LABELS) as PredictionStatus[];

export default function DashboardPage() {
  // ?animal=<id> reopens the detail panel (e.g. when coming back from the Edit profile page)
  const [searchParams, setSearchParams] = useSearchParams();
  // Filters set from Model Monitoring links: ?predictionStatus=ok | outside_model_window,model_error  and  ?hasPhoto=false
  const predictionStatus = (searchParams.get("predictionStatus") ?? "")
    .split(",")
    .filter((x): x is PredictionStatus => (PREDICTION_STATUSES as string[]).includes(x));
  const hasPhotoParam = searchParams.get("hasPhoto");
  const hasPhoto = hasPhotoParam === null ? undefined : hasPhotoParam === "true";
  const statusFilterLabel = [
    predictionStatus.length === 2 && predictionStatus.includes("outside_model_window") && predictionStatus.includes("model_error")
      ? "No prediction (over 60 days in shelter, or the model failed)"
      : predictionStatus.map((x) => STATUS_LABELS[x]).join(" or "),
    hasPhoto === false ? "No photo" : hasPhoto === true ? "Has a photo" : "",
  ]
    .filter(Boolean)
    .join(" · ");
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
    predictionStatus: predictionStatus.length ? predictionStatus : undefined,
    hasPhoto,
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

  function clearStatusFilter() {
    const next = new URLSearchParams(searchParams);
    next.delete("predictionStatus");
    next.delete("hasPhoto");
    setSearchParams(next);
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

          {statusFilterLabel && (
            <div className="-mb-2 flex items-center gap-2 text-sm">
              <span className="text-slate-500">Filtered by:</span>
              <span className="inline-flex items-center gap-1 rounded-full border border-teal-300 bg-teal-50 py-0.5 pl-3 pr-1 font-medium text-teal-800">
                {statusFilterLabel}
                <button type="button" onClick={clearStatusFilter} aria-label="Clear status filter" className="rounded-full p-0.5 hover:bg-teal-100">
                  <X className="size-3.5" />
                </button>
              </span>
            </div>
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
