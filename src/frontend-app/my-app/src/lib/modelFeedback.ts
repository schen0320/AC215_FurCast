// src/lib/modelFeedback.ts
// “All edits are logged to help evaluate and improve the models”
//
// 草稿里同时存着 AI 原始输出和员工最终值，这里把两者对比，整理成：
//   1. edits：员工改了哪些 AI 结果（给界面展示，也给后端）
//   2. buildIntakeSubmission：将来 Publish 时发给后端的完整数据
// 后端把这些存下来，就能统计“模型哪类预测最常被员工纠正”，用于评估和再训练

import type { AttributeEstimates, IntakeDraft } from "@/types/intake";

export type FeedbackModel = "photo_rating" | "attribute_estimation" | "description_generation";

export interface FieldEdit {
  model: FeedbackModel; // 哪个模型的输出被改了
  field: string; // 改了哪个字段
  aiValue: string; // AI 给的值
  finalValue: string; // 员工最终的值
}

const breedList = (a: AttributeEstimates) =>
  a.breeds.map((b) => b.breed.trim()).filter(Boolean).join(", ");

// 对比 AI 输出和最终值，返回所有被改过的字段
export function buildEditLog(draft: IntakeDraft): FieldEdit[] {
  const edits: FieldEdit[] = [];

  // ---- 封面：员工有没有换掉 AI 建议的封面 ----
  if (draft.aiSuggestedCoverId && draft.coverPhotoId !== draft.aiSuggestedCoverId) {
    const name = (id: string | null) =>
      draft.photos.find((p) => p.id === id)?.fileName ?? "(removed)";
    edits.push({
      model: "photo_rating",
      field: "coverPhoto",
      aiValue: name(draft.aiSuggestedCoverId),
      finalValue: name(draft.coverPhotoId),
    });
  }

  // ---- 属性估计 ----
  const ai = draft.aiEstimates;
  const final = draft.attributes;
  if (ai && final) {
    const compare = (field: string, a: string, b: string) => {
      if (a !== b) edits.push({ model: "attribute_estimation", field, aiValue: a, finalValue: b });
    };
    compare("species", ai.species, final.species);
    compare("breeds", breedList(ai), breedList(final));
    compare("isMixed", String(ai.isMixed), String(final.isMixed));
    compare("ageGroup", ai.ageGroup, final.ageGroup);
    compare("coatColor", ai.coatColor, final.coatColor);
  }

  // ---- 描述 ----
  if (draft.aiDescription !== null && draft.aiDescription.trim() !== draft.description.trim()) {
    edits.push({
      model: "description_generation",
      field: "description",
      aiValue: draft.aiDescription,
      finalValue: draft.description,
    });
  }

  return edits;
}

// 将来 POST /api/v1/intakes/{id}/publish 的请求体
// 照片只发 ID 和评分（照片文件本身在上传步骤已经发给后端了）
export function buildIntakeSubmission(draft: IntakeDraft) {
  return {
    intakeId: draft.id,
    submittedAt: new Date().toISOString(),
    ai: {
      photoRatings: draft.photos.map((p) => ({ photoId: p.id, rating: p.rating })),
      suggestedCoverId: draft.aiSuggestedCoverId,
      attributes: draft.aiEstimates,
      description: draft.aiDescription,
    },
    final: {
      coverPhotoId: draft.coverPhotoId,
      attributes: draft.attributes,
      profile: draft.profile,
      description: draft.description,
    },
    edits: buildEditLog(draft),
  };
}
