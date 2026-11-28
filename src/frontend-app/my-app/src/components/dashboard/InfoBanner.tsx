// src/components/dashboard/InfoBanner.tsx
import { Info } from "lucide-react";
import { Link } from "react-router";
import { DISCLAIMER } from "@/lib/modelCopy";

export default function InfoBanner({ mockMode }: { mockMode: boolean }) {
  return (
    <div className="flex gap-3 rounded-xl border border-teal-200 bg-teal-50 px-5 py-4 text-sm text-teal-900">
      <Info className="mt-0.5 size-5 shrink-0 text-teal-600" />
      <p>
        {DISCLAIMER} Staff make all decisions. Remaining stay counts days until <strong>any</strong> exit, not
        only adoption.{" "}
        <Link to="/models" className="font-semibold underline underline-offset-2 hover:text-teal-700">
          About these predictions
        </Link>
        {mockMode && (
          <span className="mt-1 block text-xs text-teal-800">
            Mock mode: data comes from built-in fixtures (VITE_API_MODE=mock), not from the FurCast server.
          </span>
        )}
      </p>
    </div>
  );
}
