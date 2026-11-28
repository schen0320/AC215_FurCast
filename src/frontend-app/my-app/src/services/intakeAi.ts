// src/services/intakeAi.ts
// 假的 AI 服务：模拟调用后端模型
//
// 每个函数的输入和输出都按以后真实 API 的格式设计：
//   接后端时，只把函数内部换成 fetch(...)，调用它的组件一行都不用改
//
// 函数都是 async 的，返回 Promise：调用方要 await 等它返回
// 类似 Python 的 async def / await

import type {
  AttributeEstimates,
  PhotoIssue,
  PhotoRating,
  ProfileDetails,
} from "@/types/intake";

// 假装网络 + 模型推理需要时间
function delay(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

// 根据字符串算出一个固定的数字：同一个文件名每次得到同样的“随机”分数
// 这样刷新页面后假数据不会乱跳，方便调试
function hashString(s: string): number {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0;
  return h;
}

// ======================================================
// 1. 照片评分
//    将来：POST /api/v1/intakes/{id}/photos/rate
// ======================================================

export interface RatePhotosRequest {
  photos: { id: string; fileName: string }[];
}

export interface RatePhotosResponse {
  ratings: Record<string, PhotoRating>; // photoId → 评分
  suggestedCoverId: string | null; // 分数最高的那张
}

const ISSUES: PhotoIssue[] = ["too_dark", "low_angle", "blurry", "cluttered"];

export async function ratePhotos(req: RatePhotosRequest): Promise<RatePhotosResponse> {
  await delay(1500);

  const ratings: Record<string, PhotoRating> = {};
  for (const photo of req.photos) {
    const h = hashString(photo.fileName);
    const score = 30 + (h % 61); // 30–90 分
    // 70 分以上认为没问题，否则挑一个问题标签
    const issue = score >= 70 ? null : ISSUES[h % ISSUES.length];
    ratings[photo.id] = { score, issue };
  }

  // 找分数最高的照片作为建议封面
  let suggestedCoverId: string | null = null;
  let best = -1;
  for (const [id, r] of Object.entries(ratings)) {
    if (r.score > best) {
      best = r.score;
      suggestedCoverId = id;
    }
  }

  return { ratings, suggestedCoverId };
}

// ======================================================
// 2. 属性估计（物种、品种、年龄、毛色）
//    将来：POST /api/v1/intakes/{id}/estimate
// ======================================================

export interface EstimateAttributesRequest {
  photoIds: string[];
}

export async function estimateAttributes(
  req: EstimateAttributesRequest
): Promise<AttributeEstimates> {
  await delay(1200);

  if (req.photoIds.length === 0) {
    throw new Error("At least one photo is required.");
  }

  // 假数据：和原型截图一致
  return {
    species: "Dog",
    confidence: 0.99,
    breeds: [
      { breed: "Pit Bull type", probability: 0.46 },
      { breed: "Labrador Retriever", probability: 0.31 },
      { breed: "Boxer", probability: 0.12 },
    ],
    isMixed: true,
    ageGroup: "Adult",
    coatColor: "Brown / White",
  };
}

// ======================================================
// 3. 生成描述文案
//    将来：POST /api/v1/intakes/{id}/description
// ======================================================

export interface GenerateDescriptionRequest {
  profile: ProfileDetails;
  attributes: AttributeEstimates;
}

export interface GenerateDescriptionResponse {
  description: string;
}

// 每次调用换一个开头，模拟 Regenerate 会得到不同的结果
let generationCount = 0;
const OPENERS = ["Meet {name}!", "Say hello to {name}!", "{name} is ready for a new home!"];

export async function generateDescription(
  req: GenerateDescriptionRequest
): Promise<GenerateDescriptionResponse> {
  await delay(1800);

  const { profile: p, attributes: a } = req;
  const name = p.name.trim() || "This friend";
  const she = p.sex === "male" ? "He" : p.sex === "female" ? "She" : "They";
  const her = p.sex === "male" ? "his" : p.sex === "female" ? "her" : "their";
  const breed = a.breeds[0]?.breed.replace(" type", "") ?? a.species;
  const breedText = a.isMixed ? `${breed} mix` : breed;

  // 根据表单内容拼句子：这样改了表单，生成的描述也会跟着变
  const sentences: string[] = [];
  sentences.push(
    OPENERS[generationCount % OPENERS.length].replace("{name}", name) +
      ` ${she} is a friendly ${a.ageGroup.toLowerCase()} ${breedText}.`
  );
  generationCount++;

  if (p.behaviorNotes.trim()) {
    sentences.push(`Staff describe ${name} as: ${p.behaviorNotes.trim()}`);
  }

  const goodWith: string[] = [];
  if (p.goodWithKids === "yes") goodWith.push("kids");
  if (p.goodWithDogs === "yes") goodWith.push("other dogs");
  if (p.goodWithCats === "yes") goodWith.push("cats");
  if (goodWith.length > 0) {
    sentences.push(`${she} has done wonderfully with ${goodWith.join(" and ")}.`);
  }

  sentences.push(`${she} has a beautiful ${a.coatColor.toLowerCase()} coat and can't wait to meet ${her} new family.`);

  return { description: sentences.join(" ") };
}

// ======================================================
// 4. 预测停留时间（FurCast 的核心模型：slow-track 预测）
//    将来：Publish 时由后端调用，结果随 POST /api/v1/intakes/{id}/publish 返回
// ======================================================

export interface PredictStayRequest {
  attributes: AttributeEstimates;
  profile: ProfileDetails;
  coverPhotoScore: number | null;
}

export interface PredictStayResponse {
  estimatedRemainingDays: number;
}

export async function predictLengthOfStay(req: PredictStayRequest): Promise<PredictStayResponse> {
  await delay(1200);

  // 假模型：用几条常识规则凑一个天数，让演示结果看起来合理
  let days = 14;
  const { attributes: a, profile: p } = req;
  if (a.ageGroup === "Senior") days += 18;
  if (a.ageGroup === "Puppy" || a.ageGroup === "Kitten") days -= 8;
  if (a.breeds[0]?.breed.toLowerCase().includes("pit bull")) days += 10;
  if (p.goodWithKids === "yes") days -= 3;
  if (p.specialNeeds.trim()) days += 7;
  if (req.coverPhotoScore !== null && req.coverPhotoScore < 50) days += 6;

  return { estimatedRemainingDays: Math.max(2, days) };
}
