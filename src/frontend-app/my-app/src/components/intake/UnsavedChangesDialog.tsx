// src/components/intake/UnsavedChangesDialog.tsx
// Confirmation dialog shown when navigating inside the app (e.g. sidebar) with unsaved changes

interface UnsavedChangesDialogProps {
  onSaveAndLeave: () => void;
  onLeave: () => void;
  onStay: () => void;
  saveLabel?: string;
  message?: string;
}

export default function UnsavedChangesDialog({
  onSaveAndLeave,
  onLeave,
  onStay,
  saveLabel = "Save draft and leave",
  message = "You have changes to this intake that haven't been saved.",
}: UnsavedChangesDialogProps) {
  return (
    // fixed inset-0: semi-transparent overlay covering the whole screen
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
          {message} What would you like to do?
        </p>

        <div className="mt-6 flex flex-col gap-2">
          <button
            type="button"
            onClick={onSaveAndLeave}
            autoFocus
            className="rounded-lg bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700"
          >
            {saveLabel}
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
