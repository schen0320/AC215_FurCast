// src/components/intake/steps/UploadPhotosStep.tsx
// 步骤 1：上传照片 + 调用 AI 评分和属性估计

import { useRef, useState, type ChangeEvent, type Dispatch } from "react";
import { LoaderCircle, Plus, Sparkles } from "lucide-react";
import type { IntakeDraft, IntakePhoto } from "@/types/intake";
import type { IntakeAction } from "@/lib/intakeReducer";
import { estimateAttributes, ratePhotos } from "@/services/intakeAi";
import PhotoCard from "@/components/intake/PhotoCard";
import { fileToResizedDataUrl } from "@/lib/image";

interface UploadPhotosStepProps {
  draft: IntakeDraft;
  dispatch: Dispatch<IntakeAction>;
}

export default function UploadPhotosStep({ draft, dispatch }: UploadPhotosStepProps) {
  // useRef：拿到隐藏的 <input type="file">，好在点击“Add photo”时调用它的 click()
  const fileInputRef = useRef<HTMLInputElement>(null);

  // 异步请求的状态只有这个步骤关心，放在组件内部，不放进 reducer
  const [loading, setLoading] = useState(false);
  const [processing, setProcessing] = useState(false); // 正在压缩刚选的照片
  const [error, setError] = useState<string | null>(null);

  // ---------- 选择文件 ----------
  async function handleFilesSelected(e: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(e.target.files ?? []).filter((f) => f.type.startsWith("image/"));
    // 清空 input，否则再选同一个文件不会触发 onChange
    e.target.value = "";
    if (files.length === 0) return;

    setProcessing(true);
    setError(null);
    try {
      // 每张照片缩小并转成可保存的 data URL（见 lib/image.ts）
      const photos: IntakePhoto[] = await Promise.all(
        files.map(async (file) => ({
          id: crypto.randomUUID(),
          fileName: file.name,
          previewUrl: await fileToResizedDataUrl(file),
          rating: null,
        }))
      );
      dispatch({ type: "photos/add", photos });
    } catch {
      setError("Some photos could not be read. Try a JPG or PNG file.");
    } finally {
      setProcessing(false);
    }
  }

  function handleRemove(photo: IntakePhoto) {
    dispatch({ type: "photos/remove", id: photo.id });
  }

  // ---------- 调用 AI ----------
  // async 函数：里面可以 await 等待假服务返回
  async function handleRunAi() {
    setLoading(true);
    setError(null);
    try {
      // Promise.all：两个请求同时发出，都返回后再继续（比一个接一个快）
      const [ratingResult, estimates] = await Promise.all([
        ratePhotos({ photos: draft.photos.map((p) => ({ id: p.id, fileName: p.fileName })) }),
        estimateAttributes({ photoIds: draft.photos.map((p) => p.id) }),
      ]);

      dispatch({
        type: "photos/applyRatings",
        ratings: ratingResult.ratings,
        suggestedCoverId: ratingResult.suggestedCoverId,
      });
      dispatch({ type: "attributes/setFromAi", estimates });
      // collapse: false：评分完保持展开，让员工看到分数和封面建议
      dispatch({ type: "step/complete", step: 1, collapse: false });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong. Please try again.");
    } finally {
      // 不管成功还是失败，都结束加载状态
      setLoading(false);
    }
  }

  const hasPhotos = draft.photos.length > 0;
  const alreadyRated = draft.completedStep >= 1;

  return (
    <div>
      {/* 照片网格：自动按宽度排成 2–4 列 */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
        {draft.photos.map((photo) => (
          <PhotoCard
            key={photo.id}
            photo={photo}
            isCover={photo.id === draft.coverPhotoId}
            onSelect={() => dispatch({ type: "photos/setCover", id: photo.id })}
            onRemove={() => handleRemove(photo)}
          />
        ))}

        {/* Add photo：真正的文件选择框是隐藏的，点这个按钮替它触发 */}
        <button
          type="button"
          onClick={() => fileInputRef.current?.click()}
          disabled={processing}
          className="flex aspect-[4/3] flex-col items-center justify-center gap-1 rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 text-sm text-slate-600 transition hover:border-teal-400 hover:text-teal-700"
        >
          {processing ? <LoaderCircle className="size-5 animate-spin" /> : <Plus className="size-5" />}
          {processing ? "Processing..." : "Add photo"}
        </button>
        <input
          ref={fileInputRef}
          type="file"
          accept="image/*"
          multiple
          onChange={handleFilesSelected}
          className="hidden"
        />
      </div>

      <div className="mt-5 flex items-center gap-3">
        <button
          type="button"
          onClick={handleRunAi}
          disabled={!hasPhotos || loading || processing}
          className="inline-flex items-center gap-2 rounded-lg bg-teal-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-teal-700 disabled:cursor-not-allowed disabled:bg-slate-300"
        >
          {loading ? <LoaderCircle className="size-4 animate-spin" /> : <Sparkles className="size-4" />}
          {loading ? "Analyzing photos..." : alreadyRated ? "Re-run AI Rating" : "AI Rating & Drafting"}
        </button>

        {!hasPhotos && <span className="text-sm text-slate-400">Add at least one photo to continue.</span>}
      </div>

      {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
    </div>
  );
}
