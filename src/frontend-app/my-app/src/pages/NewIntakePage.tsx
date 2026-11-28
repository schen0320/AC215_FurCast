// src/pages/NewIntakePage.tsx
// New Intake 页面：用 useReducer 管理整份草稿 + 步骤展开状态
//   顶部标题 | 左边 5 个步骤卡片 + 右边 Profile Summary | 底部固定栏
// 第 10 步：Save Draft 存进 localStorage、离开时提醒未保存的修改

import { useEffect, useReducer, useState } from "react";
import { useBlocker, useNavigate } from "react-router";
import StepSection from "@/components/intake/StepSection";
import IntakeFooter from "@/components/intake/IntakeFooter";
import ProfileSummary from "@/components/intake/ProfileSummary";
import UnsavedChangesDialog from "@/components/intake/UnsavedChangesDialog";
import UploadPhotosStep from "@/components/intake/steps/UploadPhotosStep";
import AttributeEstimatesStep from "@/components/intake/steps/AttributeEstimatesStep";
import ProfileDetailsStep from "@/components/intake/steps/ProfileDetailsStep";
import DescriptionDraftStep from "@/components/intake/steps/DescriptionDraftStep";
import ReviewPublishStep from "@/components/intake/steps/ReviewPublishStep";
import { INTAKE_STEPS, getStepStatus } from "@/lib/intake";
import { createInitialState, createStateFromDraft, intakeReducer } from "@/lib/intakeReducer";
import { clearDraft, loadDraft, saveDraft } from "@/lib/draftStorage";
import { addAnimalToDashboard, draftToAnimal } from "@/lib/publishAnimal";
import { predictLengthOfStay } from "@/services/intakeAi";
import type { IntakeDraft } from "@/types/intake";

// 页面第一次打开时：有保存的草稿就接着填，没有就新建
// 写在组件外面，只在 useReducer 初始化时调用一次
function initState() {
  const saved = loadDraft();
  return saved ? createStateFromDraft(saved) : createInitialState();
}

// 什么都还没做的空草稿，不算“未保存的修改”
const isBlank = (d: IntakeDraft) => d.photos.length === 0 && d.completedStep === 0;

export default function NewIntakePage() {
  const [state, dispatch] = useReducer(intakeReducer, undefined, initState);
  const { draft, expandedSteps } = state;

  // ================= 保存状态 =================
  // 不存“是否有未保存修改”这个布尔值，而是记住“上次保存时草稿的 updatedAt”
  // 当前草稿的 updatedAt 和它不一样 → 保存之后又改过 → 有未保存修改
  const [savedVersion, setSavedVersion] = useState<string | null>(() =>
    isBlank(draft) ? null : draft.updatedAt
  );
  const [lastSavedAt, setLastSavedAt] = useState<string | null>(savedVersion);
  const [saveError, setSaveError] = useState<string | null>(null);

  // 已发布的草稿不算“未保存”（它已经变成 Dashboard 上的动物了）
  const published = draft.completedStep === 5;
  const hasUnsavedChanges = !published && !isBlank(draft) && draft.updatedAt !== savedVersion;

  // 返回是否保存成功
  function handleSaveDraft(): boolean {
    const error = saveDraft(draft);
    setSaveError(error);
    if (error) return false;
    setSavedVersion(draft.updatedAt);
    setLastSavedAt(new Date().toISOString());
    return true;
  }

  function handleDiscard() {
    if (!window.confirm("Discard this draft? Photos and details will be removed.")) return;
    clearDraft();
    dispatch({ type: "draft/reset" });
    setSavedVersion(null);
    setLastSavedAt(null);
    setSaveError(null);
  }

  // ================= 发布 =================
  const navigate = useNavigate();

  async function handlePublish(): Promise<string | null> {
    if (!draft.attributes) return "Missing attribute estimates.";
    try {
      const cover = draft.photos.find((p) => p.id === draft.coverPhotoId);
      // 1. 调用“停留时间预测模型”
      const { estimatedRemainingDays } = await predictLengthOfStay({
        attributes: draft.attributes,
        profile: draft.profile,
        coverPhotoScore: cover?.rating?.score ?? null,
      });
      // 2. 转成 Animal，加进 Dashboard 的列表
      const result = addAnimalToDashboard((existing) =>
        draftToAnimal(draft, estimatedRemainingDays, existing)
      );
      if (typeof result === "string") return result;
      // 3. 草稿已经变成正式档案，删掉保存的草稿，标记第 5 步完成
      clearDraft();
      dispatch({ type: "step/complete", step: 5, collapse: false });
      setSaveError(null);
      return null;
    } catch (err) {
      return err instanceof Error ? err.message : "Could not publish.";
    }
  }

  function handleStartNew() {
    dispatch({ type: "draft/reset" });
    setSavedVersion(null);
    setLastSavedAt(null);
    setSaveError(null);
  }

  // ================= 离开页面提醒 =================

  // 1. 刷新 / 关闭标签页：浏览器自带的提醒框（文字由浏览器决定，不能自定义）
  // useEffect：hasUnsavedChanges 变化时注册或移除监听；返回的函数负责清理
  useEffect(() => {
    if (!hasUnsavedChanges) return;
    const handler = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = ""; // 部分旧浏览器需要这一行才会弹框
    };
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, [hasUnsavedChanges]);

  // 2. 站内跳转（点侧边栏等）：react-router 的 useBlocker 先拦下来，由我们的弹窗决定去留
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      hasUnsavedChanges && currentLocation.pathname !== nextLocation.pathname
  );

  // ================= Review 里的 Edit =================
  function handleEditStep(step: number) {
    dispatch({ type: "step/open", step });
    // 等 React 把展开后的卡片画到页面上，再滚动过去
    requestAnimationFrame(() => {
      document
        .getElementById(`intake-step-${step}`)
        ?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }

  function renderStepContent(step: number) {
    switch (step) {
      case 1:
        return <UploadPhotosStep draft={draft} dispatch={dispatch} />;
      case 2:
        return <AttributeEstimatesStep draft={draft} dispatch={dispatch} />;
      case 3:
        return <ProfileDetailsStep draft={draft} dispatch={dispatch} />;
      case 4:
        return <DescriptionDraftStep draft={draft} dispatch={dispatch} />;
      case 5:
        return (
          <ReviewPublishStep
            draft={draft}
            onEditStep={handleEditStep}
            onPublish={handlePublish}
            onViewDashboard={() => navigate("/")}
            onStartNew={handleStartNew}
          />
        );
    }
  }

  return (
    <main className="flex flex-1 flex-col overflow-hidden bg-slate-50">
      <header className="shrink-0 border-b border-slate-200 bg-white px-10 py-5">
        <h1 className="text-2xl font-bold text-slate-900">New Friend Profile</h1>
      </header>

      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-6xl items-start gap-6 px-10 py-8">
          <div className="flex min-w-0 flex-1 flex-col gap-5">
            {INTAKE_STEPS.map(({ step, title }) => (
              <StepSection
                key={step}
                step={step}
                title={title}
                status={getStepStatus(step, draft.completedStep)}
                expanded={expandedSteps.includes(step)}
                onToggle={() => dispatch({ type: "step/toggle", step })}
              >
                {renderStepContent(step)}
              </StepSection>
            ))}
          </div>

          <aside className="sticky top-8 w-72 shrink-0">
            <ProfileSummary draft={draft} />
          </aside>
        </div>
      </div>

      <IntakeFooter
        hasUnsavedChanges={hasUnsavedChanges}
        lastSavedAt={lastSavedAt}
        saveError={saveError}
        onSaveDraft={handleSaveDraft}
        onDiscard={handleDiscard}
      />

      {/* blocker.state === "blocked"：有一次跳转被拦下了，等用户选择 */}
      {blocker.state === "blocked" && (
        <UnsavedChangesDialog
          onSaveAndLeave={() => {
            if (handleSaveDraft()) blocker.proceed();
            else blocker.reset(); // 保存失败就留下，底栏会显示错误
          }}
          onLeave={() => blocker.proceed()}
          onStay={() => blocker.reset()}
        />
      )}
    </main>
  );
}
