// src/components/dashboard/AnimalTable.tsx
// Animal list table. Sorting, filtering and paging happen on the server (GET /animals);
// this component only renders one page and reports clicks.
// No tiers or colour thresholds: values are shown as returned, statuses as text.

import type { ReactNode } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight } from "lucide-react";
import type { Animal, AnimalSortKey, Species } from "@/api/types";
import AnimalPhoto from "@/components/common/AnimalPhoto";
import PredictionValue from "@/components/predictions/PredictionValue";
import {
  displayAdoption,
  displayBreedTop1,
  displayPhotoScore,
  displayRemaining,
} from "@/lib/predictionDisplay";

export interface SortState {
  key: AnimalSortKey;
  dir: "asc" | "desc";
}

interface AnimalTableProps {
  animals: Animal[];
  totalCount: number;
  page: number;
  pageSize: number;
  sort: SortState;
  species: Species | null;
  loading: boolean;
  showStatus?: boolean;
  onRowClick: (id: string) => void;
  onSort: (key: AnimalSortKey) => void;
  onSpeciesChange: (species: Species | null) => void;
  onPageChange: (page: number) => void;
}

export default function AnimalTable(props: AnimalTableProps) {
  const { animals, totalCount, page, pageSize, sort, loading } = props;
  const pageCount = Math.max(1, Math.ceil(totalCount / pageSize));
  const start = totalCount === 0 ? 0 : (page - 1) * pageSize + 1;
  const end = (page - 1) * pageSize + animals.length;
  const columns = props.showStatus ? 8 : 7;

  return (
    <div className="rounded-xl border border-slate-200 bg-white">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[900px] text-left text-sm">
          <thead className="text-slate-500 [&_th]:bg-slate-50 [&_th:first-child]:rounded-tl-xl [&_th:last-child]:rounded-tr-xl">
            <tr>
              <SortHeader label="Animal" sortKey="name" sort={sort} onSort={props.onSort} />
              <th className="px-4 py-3 font-medium">
                <SpeciesFilter value={props.species} onChange={props.onSpeciesChange} />
              </th>
              {props.showStatus && <th className="px-4 py-3 font-medium">Status</th>}
              <SortHeader label="Days in shelter" sortKey="days_in_shelter" sort={sort} onSort={props.onSort} />
              <SortHeader
                label="Adoption in next 30 days"
                sortKey="p_adopt_next30"
                sort={sort}
                onSort={props.onSort}
              />
              <SortHeader
                label="Median remaining stay (any exit)"
                sortKey="remaining_stay"
                sort={sort}
                onSort={props.onSort}
              />
              <SortHeader label="Photo score" sortKey="photo_score" sort={sort} onSort={props.onSort} />
              <SortHeader label="Breed (top candidate)" sortKey="breed" sort={sort} onSort={props.onSort} />
            </tr>
          </thead>

          <tbody className={loading ? "opacity-60" : ""}>
            {animals.map((animal) => (
              <AnimalRow
                key={animal.animal_id}
                animal={animal}
                showStatus={!!props.showStatus}
                onClick={() => props.onRowClick(animal.animal_id)}
              />
            ))}

            {animals.length === 0 && (
              <tr>
                <td colSpan={columns} className="px-6 py-16 text-center text-slate-400">
                  {loading ? "Loading…" : "No animals match the current filters."}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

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
  sortKey,
  sort,
  onSort,
}: {
  label: string;
  sortKey: AnimalSortKey;
  sort: SortState;
  onSort: (key: AnimalSortKey) => void;
}) {
  const isActive = sort.key === sortKey;
  const Icon = !isActive ? ArrowUpDown : sort.dir === "asc" ? ArrowUp : ArrowDown;
  return (
    <th
      className="px-4 py-3 font-medium"
      aria-sort={isActive ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}
    >
      <button
        onClick={() => onSort(sortKey)}
        className={"inline-flex items-center gap-1.5 text-left hover:text-slate-900 " + (isActive ? "text-teal-700" : "")}
      >
        {label}
        <Icon className="size-3.5 shrink-0" />
      </button>
    </th>
  );
}

function SpeciesFilter({ value, onChange }: { value: Species | null; onChange: (v: Species | null) => void }) {
  return (
    <select
      aria-label="Filter by species"
      value={value ?? ""}
      onChange={(e) => onChange((e.target.value || null) as Species | null)}
      className={
        "rounded-md border border-slate-200 bg-white px-2 py-1 text-sm font-medium outline-none focus:border-teal-500 " +
        (value ? "text-teal-700" : "text-slate-500")
      }
    >
      <option value="">All species</option>
      <option value="Dog">Dogs</option>
      <option value="Cat">Cats</option>
    </select>
  );
}

function AnimalRow({ animal, showStatus, onClick }: { animal: Animal; showStatus: boolean; onClick: () => void }) {
  const p = animal.predictions;
  const cover = animal.photos.find((ph) => ph.photo_id === animal.cover_photo_id);
  return (
    <tr onClick={onClick} className="cursor-pointer border-t border-slate-100 align-top transition-colors hover:bg-slate-50">
      <td className="px-4 py-4">
        <div className="flex items-center gap-3">
          <AnimalPhoto src={cover?.url ?? null} name={animal.name} className="size-11 shrink-0 rounded-lg" />
          <div>
            <div className="font-semibold text-slate-900">{animal.name}</div>
            <div className="text-xs text-slate-400">ID: {animal.animal_id}</div>
          </div>
        </div>
      </td>
      <td className="px-4 py-4 text-slate-600">{animal.intake.species}</td>
      {showStatus && (
        <td className="px-4 py-4 text-slate-600">{animal.status === "in_care" ? "In care" : "Exited"}</td>
      )}
      <td className="px-4 py-4 text-slate-600">
        {animal.days_in_shelter} {animal.days_in_shelter === 1 ? "day" : "days"}
      </td>
      <td className="px-4 py-4">
        <PredictionValue display={displayAdoption(p.adoption_30d, animal.days_in_shelter)} />
      </td>
      <td className="px-4 py-4">
        <PredictionValue display={displayRemaining(p.remaining_stay, animal.days_in_shelter)} />
      </td>
      <td className="px-4 py-4">
        <PredictionValue display={displayPhotoScore(p.photo_score)} />
      </td>
      <td className="px-4 py-4">
        <PredictionValue display={displayBreedTop1(p.breed)} />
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
