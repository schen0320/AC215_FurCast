import { useState } from "react";
import { CircleCheck, CircleDot, Lightbulb, PawPrint } from "lucide-react";
import type { Animal, PriorityTier, SuggestionStatus } from "@/types/animal";
import { mockAnimals, mockSummary } from "@/data/mockAnimals";
import {
  queryAnimals,
  type BreedAgeFilter,
  type SortKey,
  type SortState,
} from "@/lib/animalQuery";
import PageHeader from "@/components/dashboard/PageHeader";
import InfoBanner from "@/components/dashboard/InfoBanner";
import StatCard from "@/components/dashboard/StatCard";
import TierFilter from "@/components/dashboard/TierFilter";
import AnimalTable from "@/components/dashboard/AnimalTable";
import AnimalDetailPanel from "@/components/detail/AnimalDetailPanel";
import { usePersistentState } from "@/hooks/usePersistentState";

const PAGE_SIZE = 6;
const CURRENT_STAFF = "Jessica Martinez"; // 以后从登录信息拿
const TODAY = mockSummary.date;

export default function DashboardPage() {
  const [animals, setAnimals] = usePersistentState<Animal[]>("furcast:animals:v1", mockAnimals);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [tier, setTier] = useState<PriorityTier | null>(null);
  const [breedAge, setBreedAge] = useState<BreedAgeFilter>({ species: [], ageGroups: [] });
  const [sort, setSort] = useState<SortState | null>(null);
  const [page, setPage] = useState(1);

  const result = queryAnimals(animals, {
    tier,
    breedAge,
    search,
    sort,
    page,
    pageSize: PAGE_SIZE,
  });

  const selectedAnimal = animals.find((a) => a.id === selectedId) ?? null;

  const openSuggestionCount = result.filtered
    .flatMap((a) => a.suggestions)
    .filter((s) => s.status === "open").length;

  // ================= 事件处理 =================
  // 改变筛选 / 搜索 / 排序时回到第 1 页，否则可能停在一个空页

  function handleSearch(value: string) {
    setSearch(value);
    setPage(1);
  }

  function handleTier(next: PriorityTier) {
    // 再点一次同一个按钮 = 取消筛选
    setTier((current) => (current === next ? null : next));
    setPage(1);
  }

  function handleBreedAge(next: BreedAgeFilter) {
    setBreedAge(next);
    setPage(1);
  }

  // 点同一列循环：升序 → 降序 → 取消排序
  function handleSort(key: SortKey) {
    setSort((current) => {
      if (!current || current.key !== key) return { key, dir: "asc" };
      if (current.dir === "asc") return { key, dir: "desc" };
      return null;
    });
    setPage(1);
  }

  // 第 8 步：勾选 / 取消勾选 / Dismiss 一条建议
  function handleSuggestionChange(
    animalId: string,
    suggestionId: string,
    status: SuggestionStatus
  ) {
    // 不可变更新：不改原数组，而是生成一个新数组（类似 df.copy() 后再改）
    // React 靠“是不是新对象”来判断要不要重新渲染
    setAnimals((prev) =>
      prev.map((animal) => {
        if (animal.id !== animalId) return animal;

        const suggestion = animal.suggestions.find((s) => s.id === suggestionId);
        if (!suggestion) return animal;

        // 完成或 Dismiss 时记一条操作历史；取消勾选不记
        const newLogs =
          status === "open"
            ? []
            : [
                {
                  id: `log-${Date.now()}`,
                  description:
                    status === "done"
                      ? `Completed: ${suggestion.actionLabel}`
                      : `Suggestion dismissed: "${suggestion.actionLabel}"`,
                  staff: CURRENT_STAFF,
                  date: TODAY,
                },
              ];

        return {
          ...animal,
          suggestions: animal.suggestions.map((s) =>
            s.id === suggestionId ? { ...s, status } : s
          ),
          actionHistory: [...animal.actionHistory, ...newLogs],
        };
      })
    );
  }

  return (
    <>
      <main className="flex-1 overflow-y-auto px-10 py-10">
        <div className="mx-auto flex max-w-5xl flex-col gap-6">
          <PageHeader
            title="Today's Priorities"
            date={mockSummary.date}
            search={search}
            onSearchChange={handleSearch}
          />

          <InfoBanner animalCount={result.total} suggestionCount={openSuggestionCount} />

          <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
            <StatCard
              icon={PawPrint}
              label="Animals available for adoption"
              value={mockSummary.availableForAdoption}
            />
            <StatCard icon={CircleDot} label="Attention Needed" value={mockSummary.attentionNeeded} />
            <StatCard icon={Lightbulb} label="Priorities today" value={mockSummary.prioritiesToday} />
            <StatCard
              icon={CircleCheck}
              label="Suggestions acted on this week"
              value={mockSummary.suggestionsActedThisWeek}
            />
          </div>

          <TierFilter active={tier} onSelect={handleTier} />

          <AnimalTable
            animals={result.rows}
            totalCount={result.total}
            page={result.page}
            pageCount={result.pageCount}
            pageSize={PAGE_SIZE}
            selectedId={selectedId}
            sort={sort}
            breedAge={breedAge}
            onRowClick={setSelectedId}
            onSort={handleSort}
            onBreedAgeChange={handleBreedAge}
            onPageChange={setPage}
          />

          <p className="text-sm text-slate-400">
            Suggestions updated daily at {mockSummary.suggestionsUpdatedAt}. Model version{" "}
            {mockSummary.modelVersion}.
          </p>
        </div>
      </main>

      {selectedAnimal && (
        // 注意这里不加 key：切换动物时面板不重建，只换内容，所以不会重复播放滑入动画
        <AnimalDetailPanel
          animal={selectedAnimal}
          onClose={() => setSelectedId(null)}
          onSuggestionChange={(suggestionId, status) =>
            handleSuggestionChange(selectedAnimal.id, suggestionId, status)
          }
        />
      )}
    </>
  );
}
