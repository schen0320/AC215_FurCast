// src/components/intake/IntakeFooter.tsx
// Fixed footer: logging note, save status, Discard / Save Draft

interface IntakeFooterProps {
  hasUnsavedChanges: boolean;
  lastSavedAt: string | null; // ISO time; null = never saved
  saveError: string | null;
  onSaveDraft: () => void;
  onDiscard: () => void;
}

export default function IntakeFooter({
  hasUnsavedChanges,
  lastSavedAt,
  saveError,
  onSaveDraft,
  onDiscard,
}: IntakeFooterProps) {
  return (
    <footer className="flex items-center justify-between gap-4 border-t border-slate-200 bg-white px-10 py-4">
      <p className="text-xs text-slate-400">
        All edits are logged to help evaluate and improve the models.
      </p>

      <div className="flex items-center gap-4">
        {/* Save status priority: error > unsaved changes > saved */}
        <span className={"text-xs " + (saveError ? "text-red-600" : "text-slate-500")}>
          {saveError
            ? saveError
            : hasUnsavedChanges
              ? "Unsaved changes"
              : lastSavedAt
                ? `Saved at ${new Date(lastSavedAt).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}`
                : ""}
        </span>

        <button
          type="button"
          onClick={onDiscard}
          className="text-sm text-slate-500 underline underline-offset-2 hover:text-red-600"
        >
          Discard draft
        </button>
        <button
          type="button"
          onClick={onSaveDraft}
          disabled={!hasUnsavedChanges}
          className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 disabled:cursor-default disabled:text-slate-400 disabled:hover:bg-white"
        >
          Save Draft
        </button>
      </div>
    </footer>
  );
}
