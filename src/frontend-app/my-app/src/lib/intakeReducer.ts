// src/lib/intakeReducer.ts
// New Intake 页面的“状态机”：所有修改草稿的操作都集中在这里
//
// useReducer 的思路：
//   组件不直接改数据，而是“派发一个动作”（dispatch({ type: "photos/add", ... })）
//   reducer 收到 (当前状态, 动作)，返回一个新状态
// 好处：页面有十几种操作，规则全在这一个文件里，一眼能看清“每个操作改了什么”
// reducer 必须是纯函数：不调接口、不改原对象，只根据输入算出新状态

import type {
  AttributeEstimates,
  CompletedStep,
  IntakeDraft,
  IntakePhoto,
  PhotoRating,
  ProfileDetails,
} from "@/types/intake";
import { createEmptyDraft } from "@/lib/intake";

// ---------- 状态 ----------

export interface IntakeState {
  draft: IntakeDraft; // 要保存 / 提交的数据
  expandedSteps: number[]; // 界面状态：哪些步骤卡片是展开的（不保存）
}

export function createInitialState(): IntakeState {
  return { draft: createEmptyDraft(), expandedSteps: [1] };
}

// 从保存的草稿恢复：只展开当前进行中的那一步
export function createStateFromDraft(draft: IntakeDraft): IntakeState {
  return { draft, expandedSteps: [Math.min(draft.completedStep + 1, 5)] };
}

// ---------- 动作 ----------
// 每种操作一个 type，后面跟它需要的数据
// TypeScript 会检查：派发动作时字段写错、少写，都会报错

export type IntakeAction =
  | { type: "photos/add"; photos: IntakePhoto[] }
  | { type: "photos/remove"; id: string }
  | { type: "photos/setCover"; id: string }
  | {
      type: "photos/applyRatings";
      ratings: Record<string, PhotoRating>;
      suggestedCoverId: string | null;
    }
  | { type: "attributes/setFromAi"; estimates: AttributeEstimates }
  | { type: "attributes/update"; patch: Partial<AttributeEstimates> }
  | { type: "profile/update"; patch: Partial<ProfileDetails> }
  | { type: "description/set"; text: string; fromAi: boolean }
  // collapse：完成后要不要折叠这一步（默认折叠；步骤 1 评分后要看结果，所以不折叠）
  | { type: "step/complete"; step: number; collapse?: boolean }
  | { type: "draft/reset" }
  | { type: "step/toggle"; step: number }
  | { type: "step/open"; step: number };

// ---------- reducer ----------

export function intakeReducer(state: IntakeState, action: IntakeAction): IntakeState {
  // 小工具：修改草稿，并顺便更新 updatedAt
  const withDraft = (patch: Partial<IntakeDraft>): IntakeState => ({
    ...state,
    draft: { ...state.draft, ...patch, updatedAt: new Date().toISOString() },
  });

  const { draft } = state;

  switch (action.type) {
    // ===== 照片 =====

    case "photos/add":
      return withDraft({
        photos: [...draft.photos, ...action.photos],
        // 还没有封面时，第一张新照片自动当封面
        coverPhotoId: draft.coverPhotoId ?? action.photos[0]?.id ?? null,
      });

    case "photos/remove": {
      const photos = draft.photos.filter((p) => p.id !== action.id);
      // 删的正好是封面：换成剩下的第一张
      const coverPhotoId =
        draft.coverPhotoId === action.id ? (photos[0]?.id ?? null) : draft.coverPhotoId;
      return withDraft({ photos, coverPhotoId });
    }

    case "photos/setCover":
      return withDraft({ coverPhotoId: action.id });

    case "photos/applyRatings": {
      // 把分数填进每张照片，再按分数从高到低排序（没评分的排最后）
      const photos = draft.photos
        .map((p) => ({ ...p, rating: action.ratings[p.id] ?? p.rating }))
        .sort((a, b) => (b.rating?.score ?? -1) - (a.rating?.score ?? -1));
      return withDraft({
        photos,
        coverPhotoId: action.suggestedCoverId ?? draft.coverPhotoId,
        aiSuggestedCoverId: action.suggestedCoverId,
      });
    }

    // ===== AI 属性 =====

    case "attributes/setFromAi":
      // aiEstimates 存原始结果，以后不再改；attributes 是员工可编辑的副本
      return withDraft({ aiEstimates: action.estimates, attributes: action.estimates });

    case "attributes/update":
      if (!draft.attributes) return state;
      return withDraft({ attributes: { ...draft.attributes, ...action.patch } });

    // ===== 档案 / 描述 =====

    case "profile/update":
      return withDraft({ profile: { ...draft.profile, ...action.patch } });

    case "description/set":
      return withDraft({
        description: action.text,
        // AI 生成的版本另存一份，用于和员工修改后的版本对比
        aiDescription: action.fromAi ? action.text : draft.aiDescription,
      });

    // ===== 步骤流转 =====

    case "step/complete": {
      // 进度只会前进不会后退：回去改第 2 步再点 Looks good，不影响已完成的第 4 步
      const completedStep = Math.max(draft.completedStep, action.step) as CompletedStep;
      const next = action.step + 1;
      // 完成的这步折叠（除非 collapse: false），下一步展开
      const expandedSteps =
        action.collapse === false
          ? [...state.expandedSteps]
          : state.expandedSteps.filter((s) => s !== action.step);
      if (next <= 5 && !expandedSteps.includes(next)) expandedSteps.push(next);
      return { ...withDraft({ completedStep }), expandedSteps };
    }

    case "draft/reset":
      // 丢弃草稿，回到全新的空白状态
      return createInitialState();

    case "step/open":
      // 和 toggle 不同：已经展开就保持展开（Review 里点 Edit 用）
      if (action.step > draft.completedStep + 1) return state;
      if (state.expandedSteps.includes(action.step)) return state;
      return { ...state, expandedSteps: [...state.expandedSteps, action.step] };

    case "step/toggle": {
      // 锁定的步骤不能展开
      if (action.step > draft.completedStep + 1) return state;
      const isOpen = state.expandedSteps.includes(action.step);
      return {
        ...state,
        expandedSteps: isOpen
          ? state.expandedSteps.filter((s) => s !== action.step)
          : [...state.expandedSteps, action.step],
      };
    }
  }
}
