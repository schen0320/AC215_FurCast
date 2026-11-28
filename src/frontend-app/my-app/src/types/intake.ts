// src/types/intake.ts
// New Intake 页面的数据结构：整个流程是在填写一份“草稿”（IntakeDraft）

import type { AgeGroup, Species } from "@/types/animal";

// ---------- 通用选项 ----------

export type YesNoUnknown = "yes" | "no" | "unknown";
export type Sex = "female" | "male" | "unknown";
export type VaccinationStatus = "fully" | "partial" | "none" | "unknown";

// ---------- 步骤 1：照片 ----------

// 照片评分模型能发现的问题；null = 没问题
export type PhotoIssue = "too_dark" | "low_angle" | "blurry" | "cluttered" | null;

export interface PhotoRating {
  score: number; // 0–100
  issue: PhotoIssue;
}

export interface IntakePhoto {
  id: string;
  fileName: string;
  previewUrl: string; // 本地预览地址；接后端后换成上传后的 URL
  rating: PhotoRating | null; // 还没评分时是 null
}

// ---------- 步骤 2：AI 属性估计 ----------

export interface BreedPrediction {
  breed: string;
  probability: number; // 0–1
}

export interface AttributeEstimates {
  species: Species;
  confidence: number; // 0–1，整体置信度
  breeds: BreedPrediction[]; // 按概率从高到低
  isMixed: boolean;
  ageGroup: AgeGroup;
  coatColor: string;
}

// ---------- 步骤 3：档案字段 ----------

export interface ProfileDetails {
  name: string;
  sex: Sex;
  intakeDate: string; // "2026-10-15"
  spayedNeutered: boolean | null; // null = 还没选
  vaccination: VaccinationStatus;
  goodWithKids: YesNoUnknown;
  goodWithDogs: YesNoUnknown;
  goodWithCats: YesNoUnknown;
  specialNeeds: string;
  behaviorNotes: string;
}

// ---------- 整份草稿 ----------

// 0 = 一步都没完成；5 = 全部完成（已发布）
export type CompletedStep = 0 | 1 | 2 | 3 | 4 | 5;

export interface IntakeDraft {
  id: string;
  photos: IntakePhoto[];
  // 封面只存一个 ID，而不是每张照片一个 isCover 布尔值：
  // 这样不可能出现“两张都是封面”这种矛盾状态
  coverPhotoId: string | null;
  aiSuggestedCoverId: string | null; // AI 建议的封面，用来对比员工最终选了哪张

  // AI 原始输出 vs 员工确认后的值，分开存
  // 两者的差异就是模型的评估 / 再训练数据（“All edits are logged...”）
  aiEstimates: AttributeEstimates | null; // 永远不改
  attributes: AttributeEstimates | null; // 员工可以编辑

  profile: ProfileDetails;

  aiDescription: string | null; // AI 最近一次生成的原文
  description: string; // 员工编辑后的版本

  completedStep: CompletedStep;
  updatedAt: string; // ISO 时间
}

// ---------- 步骤卡片的状态（由 completedStep 现算，不存储）----------

export type StepStatus = "locked" | "active" | "completed";
