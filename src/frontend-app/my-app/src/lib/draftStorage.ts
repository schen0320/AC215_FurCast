// src/lib/draftStorage.ts
// 草稿的读 / 写 / 删（localStorage）
//
// 为什么不复用 usePersistentState：
//   那个 hook 是“每次修改都自动保存”，而这一页有明确的 Save Draft 按钮，
//   还要提示“有未保存的修改”。自动保存的话就永远不存在“未保存”了，两者冲突
//   所以这里写成三个普通函数，由页面在点按钮时调用

import type { IntakeDraft } from "@/types/intake";
import { createEmptyDraft } from "@/lib/intake";

const STORAGE_KEY = "furcast:intake-draft:v1";

export function loadDraft(): IntakeDraft | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    // 和空草稿合并：以后给草稿加了新字段，旧版本保存的草稿也能正常读取
    return { ...createEmptyDraft(), ...(JSON.parse(raw) as Partial<IntakeDraft>) };
  } catch {
    return null; // 数据损坏就当没有草稿
  }
}

// 返回 null 表示成功；失败时返回错误信息（最常见是照片太多超出容量）
export function saveDraft(draft: IntakeDraft): string | null {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(draft));
    return null;
  } catch (err) {
    if (err instanceof DOMException && err.name === "QuotaExceededError") {
      return "Draft is too large to save in the browser. Try removing a few photos.";
    }
    return "Could not save draft.";
  }
}

export function clearDraft(): void {
  try {
    localStorage.removeItem(STORAGE_KEY);
  } catch {
    // 忽略
  }
}
