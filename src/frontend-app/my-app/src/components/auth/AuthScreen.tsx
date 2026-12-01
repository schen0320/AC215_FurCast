import type { ReactNode } from "react";
import { PawPrint } from "lucide-react";
import { Link } from "react-router";

export const authInput = "w-full rounded-xl border border-white/15 bg-white/[0.065] px-3.5 py-3 text-sm text-[#f8f5ee] outline-none transition-colors placeholder:text-[#a39b90] focus:border-[#8de6ca] focus:ring-2 focus:ring-[#8de6ca]/20 aria-invalid:border-rose-400";
export const authPrimary = "flex w-full items-center justify-center gap-2 rounded-xl bg-[#b6f1db] px-4 py-3 text-sm font-semibold text-[#142e26] transition-colors hover:bg-[#d3ffed] focus-visible:outline-2 focus-visible:outline-offset-3 disabled:opacity-55";
export const authSecondary = "mt-3 w-full rounded-xl border border-white/20 bg-white/[0.045] px-4 py-3 text-sm font-semibold text-[#f8f5ee] transition-colors hover:bg-white/10 focus-visible:outline-2 focus-visible:outline-offset-3 disabled:opacity-55";

export default function AuthScreen({ children }: { children: ReactNode }) {
  return (
    <main className="relative isolate grid min-h-svh place-items-center overflow-hidden bg-[#101412] px-5 py-8 text-[#f8f5ee] sm:py-10">
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_14%_12%,#29443b_0,transparent_52%),radial-gradient(ellipse_at_94%_100%,#352c23_0,transparent_57%)]" />
      <div className="w-full max-w-[29rem]">
        <Link to="/" className="mb-6 inline-flex items-center gap-2.5 rounded-xl text-lg font-semibold tracking-tight focus-visible:outline-2 focus-visible:outline-offset-4">
          <span className="grid size-9 place-items-center rounded-xl border border-white/15 bg-white/10 text-[#b6f1db]">
            <PawPrint aria-hidden="true" className="size-4" />
          </span>
          FurCast
        </Link>
        <section className="rounded-[2rem] border border-white/12 bg-[#181c19]/90 p-6 shadow-[0_28px_96px_-32px_#000c] backdrop-blur-xl sm:p-9 [&_label>span:first-child]:text-[#e2ddd3] [&_label>span:last-child:not(:first-child)]:text-rose-300">
          {children}
        </section>
      </div>
    </main>
  );
}
