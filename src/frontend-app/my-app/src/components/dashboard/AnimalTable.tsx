import { useState, type ReactNode } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight, Funnel } from "lucide-react";
import type { AgeGroup, AnimalSortKey, AnimalSummary, Species } from "@/types/api";
import AnimalPhoto from "@/components/common/AnimalPhoto";
import PredictionValue from "@/components/common/PredictionValue";
import { displayAdoption, displayPhotoScore, displayRemaining } from "@/lib/predictionDisplay";

export interface SortState {
  key: AnimalSortKey;
  dir: "asc" | "desc";
}

export interface BreedAgeFilter {
  species: Species[];
  ageGroups: AgeGroup[];
}

interface AnimalTableProps {
  animals: AnimalSummary[];
  totalCount: number;
  page: number;
  pageCount: number;
  pageSize: number;
  selectedId: string | null;
  sort: SortState | null;
  breedAge: BreedAgeFilter;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  onRowClick: (id: string) => void;
  onSort: (key: AnimalSortKey) => void;
  onBreedAgeChange: (next: BreedAgeFilter) => void;
  onPageChange: (page: number) => void;
}

const COLS = 6;

export default function AnimalTable(props: AnimalTableProps) {
  const { animals, totalCount, page, pageCount, pageSize, selectedId, sort, loading, error } = props;
  const start = totalCount === 0 ? 0 : (page - 1) * pageSize + 1;
  const end = (page - 1) * pageSize + animals.length;

  return (
    <div className="rounded-xl border border-slate-200 bg-white">
      <table className="w-full text-left text-sm">
        <thead className="text-slate-500 [&_th]:bg-slate-50 [&_th]:align-top [&_th:first-child]:rounded-tl-xl [&_th:last-child]:rounded-tr-xl">
          <tr>
            <SortHeader label="Animal Name" sortKey="name" sort={sort} onSort={props.onSort} />
            <th className="px-4 py-3 font-medium">
              <BreedAgeFilterMenu value={props.breedAge} onChange={props.onBreedAgeChange} />
            </th>
            <SortHeader label="Days in Shelter" sortKey="daysInShelter" sort={sort} onSort={props.onSort} />
            <SortHeader label="Adoption in next 30 days" sortKey="pAdoptNext30" sort={sort} onSort={props.onSort} />
            <SortHeader label="Est. Remaining Stay" hint="until any exit, not only adoption" sortKey="remainingStay" sort={sort} onSort={props.onSort} />
            <SortHeader label="Photo Score" hint="≠ adoption probability" sortKey="photoScore" sort={sort} onSort={props.onSort} />
          </tr>
        </thead>

        <tbody className={loading && animals.length > 0 ? "opacity-60" : ""}>
          {animals.map((animal) => (
            <AnimalRow key={animal.id} animal={animal} selected={animal.id === selectedId} onClick={() => props.onRowClick(animal.id)} />
          ))}

          {/* loading / error / empty states */}
          {animals.length === 0 && (
            <tr>
              <td colSpan={COLS} className="px-6 py-16 text-center text-slate-400">
                {error ? (
                  <span role="alert" className="text-red-600">
                    Could not load animals: {error}{" "}
                    <button onClick={props.onRetry} className="font-medium underline underline-offset-2">
                      Retry
                    </button>
                  </span>
                ) : loading ? (
                  "Loading animals…"
                ) : (
                  "No animals match the current filters."
                )}
              </td>
            </tr>
          )}
        </tbody>
      </table>

      <div className="flex items-center justify-between border-t border-slate-200 px-6 py-4 text-sm text-slate-500">
        <span>
          Showing {start}-{end} of {totalCount} animals
        </span>
        <div className="flex items-center gap-2">
          <PageButton disabled={page <= 1} onClick={() => props.onPageChange(page - 1)} label="Previous page">
            <ChevronLeft className="size-4" />
          </PageButton>
          {Array.from({ length: pageCount }, (_, i) => i + 1).map((n) => (
            <PageButton key={n} active={n === page} onClick={() => props.onPageChange(n)}>
              {n}
            </PageButton>
          ))}
          <PageButton disabled={page >= pageCount} onClick={() => props.onPageChange(page + 1)} label="Next page">
            <ChevronRight className="size-4" />
          </PageButton>
        </div>
      </div>
    </div>
  );
}

function SortHeader({
  label,
  hint,
  sortKey,
  sort,
  onSort,
}: {
  label: string;
  hint?: string; // meaning-changing note, shown directly in the header
  sortKey: AnimalSortKey;
  sort: SortState | null;
  onSort: (key: AnimalSortKey) => void;
}) {
  const isActive = sort?.key === sortKey;
  const Icon = !isActive ? ArrowUpDown : sort.dir === "asc" ? ArrowUp : ArrowDown;
  return (
    <th className="px-4 py-3 font-medium" aria-sort={isActive ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}>
      <button
        onClick={() => onSort(sortKey)}
        className={"inline-flex items-center gap-1.5 text-left hover:text-slate-900 " + (isActive ? "text-teal-700" : "")}
      >
        {label}
        <Icon className="size-3.5 shrink-0" />
      </button>
      {hint && <div className="mt-0.5 text-[11px] font-normal text-slate-400">{hint}</div>}
    </th>
  );
}

// ---------- Breed & Age filter (server-side: species / ageGroup query params) ----------

const SPECIES_OPTIONS: Species[] = ["Dog", "Cat"];
const AGE_OPTIONS: AgeGroup[] = ["Puppy", "Kitten", "Young", "Adult", "Senior"];

function toggle<T>(list: T[], item: T): T[] {
  return list.includes(item) ? list.filter((x) => x !== item) : [...list, item];
}

function BreedAgeFilterMenu({ value, onChange }: { value: BreedAgeFilter; onChange: (next: BreedAgeFilter) => void }) {
  const [open, setOpen] = useState(false);
  const activeCount = value.species.length + value.ageGroups.length;

  return (
    <div className="relative">
      <button
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className={"inline-flex items-center gap-1.5 hover:text-slate-900 " + (activeCount > 0 ? "text-teal-700" : "")}
      >
        Breed &amp; Age
        <Funnel className="size-3.5" />
        {activeCount > 0 && <span className="rounded-full bg-teal-600 px-1.5 text-xs text-white">{activeCount}</span>}
      </button>

      {open && (
        <>
          <div className="fixed inset-0 z-10" onClick={() => setOpen(false)} />
          <div className="absolute left-0 top-full z-20 mt-2 w-60 rounded-xl border border-slate-200 bg-white p-4 font-normal text-slate-700 shadow-lg">
            <FilterGroup title="Species">
              {SPECIES_OPTIONS.map((s) => (
                <Checkbox key={s} label={s} checked={value.species.includes(s)} onChange={() => onChange({ ...value, species: toggle(value.species, s) })} />
              ))}
            </FilterGroup>
            <FilterGroup title="Age">
              {AGE_OPTIONS.map((age) => (
                <Checkbox key={age} label={age} checked={value.ageGroups.includes(age)} onChange={() => onChange({ ...value, ageGroups: toggle(value.ageGroups, age) })} />
              ))}
            </FilterGroup>
            <button
              onClick={() => onChange({ species: [], ageGroups: [] })}
              disabled={activeCount === 0}
              className="mt-1 text-xs text-slate-500 underline underline-offset-2 hover:text-slate-800 disabled:opacity-40"
            >
              Clear filters
            </button>
          </div>
        </>
      )}
    </div>
  );
}

function FilterGroup({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="mb-3">
      <div className="mb-1.5 flex items-center gap-1 text-xs font-semibold uppercase tracking-wide text-slate-400">
        {title}
      </div>
      <div className="flex flex-col gap-1.5">{children}</div>
    </div>
  );
}

function Checkbox({ label, checked, onChange }: { label: string; checked: boolean; onChange: () => void }) {
  return (
    <label className="flex cursor-pointer items-center gap-2 text-sm">
      <input type="checkbox" checked={checked} onChange={onChange} className="size-4 accent-teal-600" />
      {label}
    </label>
  );
}

function AnimalRow({ animal, selected, onClick }: { animal: AnimalSummary; selected: boolean; onClick: () => void }) {
  const p = animal.predictions;
  return (
    <tr
      onClick={onClick}
      className={"cursor-pointer border-t border-slate-100 align-top transition-colors " + (selected ? "bg-teal-50" : "hover:bg-slate-50")}
    >
      <td className="px-4 py-4">
        <div className="flex items-center gap-3">
          <AnimalPhoto src={animal.photoUrl} name={animal.name} className="size-11 shrink-0 rounded-lg" />
          <div>
            {/* A real button so the row is reachable by keyboard and findable by role */}
            <button
              type="button"
              aria-label={`Open details for ${animal.name}`}
              onClick={(e) => {
                e.stopPropagation();
                onClick();
              }}
              className="text-left font-semibold text-slate-900 hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
            >
              {animal.name}
            </button>
            <div className="text-xs text-slate-400">ID: #{animal.id}</div>
          </div>
        </div>
      </td>
      <td className="px-4 py-4 text-slate-600">
        {animal.species} • {animal.breed ?? "Breed unknown"} / {animal.ageGroup ?? "Age unknown"}
      </td>
      <td className="px-4 py-4 text-slate-600">{animal.daysInShelter} days</td>
      <td className="px-4 py-4">
        <PredictionValue display={displayAdoption(p.adoption30d, animal.daysInShelter)} label="adoption probability" />
      </td>
      <td className="px-4 py-4">
        <PredictionValue display={displayRemaining(p.remainingStay, animal.daysInShelter)} label="remaining stay" />
      </td>
      <td className="px-4 py-4">
        <PredictionValue display={displayPhotoScore(p.photoScore)} label="photo score" />
      </td>
    </tr>
  );
}

function PageButton({
  children,
  active = false,
  disabled = false,
  onClick,
  label,
}: {
  children: ReactNode;
  active?: boolean;
  disabled?: boolean;
  onClick: () => void;
  label?: string;
}) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      aria-label={label}
      aria-current={active ? "page" : undefined}
      className={
        "flex size-9 items-center justify-center rounded-lg border text-sm transition disabled:cursor-not-allowed disabled:opacity-40 " +
        (active ? "border-teal-300 bg-teal-50 font-medium text-teal-700" : "border-slate-200 text-slate-600 hover:bg-slate-50")
      }
    >
      {children}
    </button>
  );
}
