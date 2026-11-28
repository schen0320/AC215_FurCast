// src/components/intake/UnsavedChangesDialog.tsx
// 站内跳转（点侧边栏）时，如果有未保存的修改，弹出这个确认框

interface UnsavedChangesDialogProps {
  onSaveAndLeave: () => void;
  onLeave: () => void;
  onStay: () => void;
}

export default function UnsavedChangesDialog({ onSaveAndLeave, onLeave, onStay }: UnsavedChangesDialogProps) {
  return (
    // fixed inset-0：铺满整个屏幕的半透明遮罩
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="unsaved-title"
        className="w-full max-w-sm rounded-xl bg-white p-6 shadow-xl"
      >
        <h2 id="unsaved-title" className="text-lg font-semibold text-slate-900">
          Unsaved changes
        </h2>
        <p className="mt-2 text-sm text-slate-600">
          You have changes to this intake that haven't been saved. What would you like to do?
        </p>

        <div className="mt-6 flex flex-col gap-2">
          <button
            type="button"
            onClick={onSaveAndLeave}
            autoFocus
            className="rounded-lg bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700"
          >
            Save draft and leave
          </button>
          <button
            type="button"
            onClick={onLeave}
            className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-red-600 hover:bg-red-50"
          >
            Leave without saving
          </button>
          <button
            type="button"
            onClick={onStay}
            className="rounded-lg px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100"
          >
            Stay on this page
          </button>
        </div>
      </div>
    </div>
  );
}
