// src/lib/publishAnimal.ts
// Publish：把填好的草稿转换成 Dashboard 用的 Animal，并加进 Dashboard 的列表
//
// 两个页面怎么共享数据：
//   Dashboard 的动物列表用 usePersistentState 存在 localStorage 的 "furcast:animals:v1" 里
//   这里往同一个 key 追加一只动物；回到 Dashboard 时它重新读取，就能看到新动物
// 接后端后：直接 POST /api/v1/intakes/{id}/publish，后端写数据库，Dashboard 从 API 读

import type { Animal, PriorityTier, Suggestion } from "@/types/animal";
import type { IntakeDraft } from "@/types/intake";
import { mockAnimals } from "@/data/mockAnimals";
import { PHOTO_ISSUE_LABELS, todayIso } from "@/lib/intake";

// 必须和 DashboardPage 里 usePersistentState 用的 key 一致
const ANIMALS_STORAGE_KEY = "furcast:animals:v1";

// 发布前检查：返回缺少的内容，空数组 = 可以发布
export function getPublishBlockers(draft: IntakeDraft): string[] {
  const missing: string[] = [];
  if (draft.photos.length === 0) missing.push("at least one photo");
  if (!draft.attributes) missing.push("AI attribute estimates");
  if (!draft.profile.name.trim()) missing.push("a name");
  if (!draft.description.trim()) missing.push("a description");
  return missing;
}

// 和 Dashboard 用同一套分级规则
function tierFromDays(days: number): PriorityTier {
  if (days >= 20) return "attention";
  if (days >= 10) return "moderate";
  return "likely_soon";
}

// "2026-10-01" 到今天过了几天
function daysSince(isoDate: string): number {
  const [y, m, d] = isoDate.split("-").map(Number);
  const [ty, tm, td] = todayIso().split("-").map(Number);
  const ms = Date.UTC(ty, tm - 1, td) - Date.UTC(y, m - 1, d);
  return Math.max(0, Math.round(ms / 86_400_000));
}

function readAnimals(): Animal[] {
  try {
    const raw = localStorage.getItem(ANIMALS_STORAGE_KEY);
    // 还没存过（Dashboard 没被修改过）：以假数据为基础
    return raw ? (JSON.parse(raw) as Animal[]) : mockAnimals;
  } catch {
    return mockAnimals;
  }
}

// 草稿 → Animal
export function draftToAnimal(draft: IntakeDraft, estimatedRemainingDays: number, existing: Animal[]): Animal {
  const attrs = draft.attributes!;
  const cover = draft.photos.find((p) => p.id === draft.coverPhotoId) ?? draft.photos[0];
  const score = cover?.rating?.score ?? 0;
  const issue = cover?.rating?.issue ?? null;

  // 生成一个不重复的 4 位 ID
  const usedIds = new Set(existing.map((a) => a.id));
  let id = "";
  do {
    id = String(5000 + Math.floor(Math.random() * 5000));
  } while (usedIds.has(id));

  const topBreed = attrs.breeds[0]?.breed.replace(/ type$/, "") ?? "Unknown";

  // 封面照片有问题时，自动加一条“重拍照片”的建议
  const suggestions: Suggestion[] = issue
    ? [
        {
          id: `s-${id}-1`,
          message: `The cover photo was flagged: ${PHOTO_ISSUE_LABELS[issue].toLowerCase()}.`,
          actionLabel: "Retake photo",
          status: "open",
        },
      ]
    : [];

  return {
    id,
    name: draft.profile.name.trim(),
    species: attrs.species,
    breed: attrs.isMixed ? `${topBreed} Mix` : topBreed,
    ageGroup: attrs.ageGroup,
    daysInShelter: daysSince(draft.profile.intakeDate),
    estimatedRemainingDays,
    priorityTier: tierFromDays(estimatedRemainingDays),
    photoScore: score,
    photoFeedback: issue
      ? `Photo flagged as "${PHOTO_ISSUE_LABELS[issue]}". A brighter, eye-level photo could help.`
      : "Good photo.",
    photoUrl: cover?.previewUrl ?? "",
    isFeaturedOnHomepage: false,
    suggestions,
    actionHistory: [
      { id: `a-${id}-1`, description: "Profile published", staff: "Jessica Martinez", date: todayIso() },
    ],
  };
}

// 加到 Dashboard 列表最前面；返回错误信息或 null
export function addAnimalToDashboard(build: (existing: Animal[]) => Animal): Animal | string {
  const existing = readAnimals();
  const animal = build(existing);
  try {
    localStorage.setItem(ANIMALS_STORAGE_KEY, JSON.stringify([animal, ...existing]));
    return animal;
  } catch {
    return "Could not save the new animal. Browser storage may be full.";
  }
}
