// src/lib/intake.ts
// intake 相关的小工具：显示文字、新建空草稿、计算步骤状态

import type { AgeGroup } from "@/types/animal";
import type {
  AttributeEstimates,
  CompletedStep,
  IntakeDraft,
  PhotoIssue,
  Sex,
  StepStatus,
  VaccinationStatus,
} from "@/types/intake";

// ---------- 显示用的文字 ----------
// 数据里存简短的代码（"too_dark"），界面上显示人能读的文字（"Too dark"）
// 好处：以后改文案或做多语言，只改这里

export const PHOTO_ISSUE_LABELS: Record<Exclude<PhotoIssue, null>, string> = {
  too_dark: "Too dark",
  low_angle: "Low angle",
  blurry: "Blurry",
  cluttered: "Busy background",
};

export const SEX_LABELS: Record<Sex, string> = {
  female: "Female",
  male: "Male",
  unknown: "Unknown",
};

export const VACCINATION_LABELS: Record<VaccinationStatus, string> = {
  fully: "Fully Vaccinated",
  partial: "Partially Vaccinated",
  none: "Not Vaccinated",
  unknown: "Unknown",
};

// 年龄段后面的括号说明，原型里是 "Adult (1-7 yrs)"
export const AGE_HINTS: Record<AgeGroup, string> = {
  Puppy: "under 6 mo",
  Kitten: "under 6 mo",
  Young: "6 mo-1 yr",
  Adult: "1-7 yrs",
  Senior: "7+ yrs",
};

// 品种显示：取概率最高的品种，混种加 "mix"
// { breeds: [{ breed: "Pit Bull type" }], isMixed: true } → "Pit Bull mix"
export function formatBreedLabel(attrs: AttributeEstimates): string {
  const top = attrs.breeds[0]?.breed.replace(/ type$/, "") ?? "Unknown breed";
  return attrs.isMixed ? `${top} mix` : top;
}

// ---------- AI 原始结果 vs 员工修改 ----------

// 品种列表转成一个字符串，方便比较：["Pit Bull type","Boxer"] → "Pit Bull type, Boxer"
function breedNames(attrs: AttributeEstimates): string {
  return attrs.breeds.map((b) => b.breed.trim()).filter(Boolean).join(", ");
}
// 返回员工改过的属性名，用于在 Review 里标记 “Edited”
// 这份差异以后会随提交一起发给后端，作为模型评估数据
export function getEditedAttributeFields(
  ai: AttributeEstimates | null,
  current: AttributeEstimates | null
): Set<string> {
  const edited = new Set<string>();
  if (!ai || !current) return edited;
  if (ai.species !== current.species) edited.add("species");
  if (breedNames(ai) !== breedNames(current) || ai.isMixed !== current.isMixed) {
    edited.add("breed");
  }
  if (ai.ageGroup !== current.ageGroup) edited.add("ageGroup");
  if (ai.coatColor !== current.coatColor) edited.add("coatColor");
  return edited;
}

// ---------- 步骤定义 ----------

export const INTAKE_STEPS = [
  { step: 1, title: "Upload Photos", summaryLabel: "Upload photos" },
  { step: 2, title: "AI Rating & Attribute Estimates", summaryLabel: "AI rating" },
  { step: 3, title: "Profile Details", summaryLabel: "Profile details" },
  { step: 4, title: "Description Draft", summaryLabel: "Description draft" },
  { step: 5, title: "Review & Publish", summaryLabel: "Review & publish" },
] as const;

// 某一步现在是什么状态：已完成 / 进行中 / 锁定
// 例：completedStep = 3 → 第 1–3 步已完成，第 4 步进行中，第 5 步锁定
export function getStepStatus(step: number, completedStep: CompletedStep): StepStatus {
  if (step <= completedStep) return "completed";
  if (step === completedStep + 1) return "active";
  return "locked";
}

// ---------- 新建空草稿 ----------

export function todayIso(): string {
  const d = new Date();
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${mm}-${dd}`;
}

export function createEmptyDraft(): IntakeDraft {
  return {
    id: `draft-${Date.now()}`,
    photos: [],
    coverPhotoId: null,
    aiSuggestedCoverId: null,
    aiEstimates: null,
    attributes: null,
    profile: {
      name: "",
      sex: "unknown",
      intakeDate: todayIso(),
      spayedNeutered: null,
      vaccination: "unknown",
      goodWithKids: "unknown",
      goodWithDogs: "unknown",
      goodWithCats: "unknown",
      specialNeeds: "",
      behaviorNotes: "",
    },
    aiDescription: null,
    description: "",
    completedStep: 0,
    updatedAt: new Date().toISOString(),
  };
}
