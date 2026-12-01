import { useEffect, useRef, useState } from "react";
import { ArrowRight, ChevronLeft, ChevronRight, Pause, PawPrint, Play } from "lucide-react";
import { Link } from "react-router";
import { USE_MOCK } from "@/config/env";
import { useSession } from "@/lib/session";

const clips = [
  {
    name: "sleeping-puppies",
    label: "Puppies asleep together",
    position: "56% 53%",
    credit: "khanhhoangminh",
    source: "https://www.pexels.com/video/close-up-of-adorable-puppies-sleeping-15540586/",
  },
  {
    name: "petting-a-dog",
    label: "Petting a shelter dog",
    position: "71% 56%",
    credit: "cottonbro studio",
    source: "https://www.pexels.com/video/person-petting-a-dog-6568506/",
  },
  {
    name: "holding-a-dog",
    label: "A rescue dog in safe hands",
    position: "45% 46%",
    credit: "cottonbro studio",
    source: "https://www.pexels.com/video/woman-holding-a-dog-6568969/",
  },
];

const control = "grid size-10 place-items-center rounded-full text-[#eeeae1] transition-colors hover:bg-white/15 focus-visible:outline-2 focus-visible:outline-offset-2";

export default function LandingPage() {
  const session = useSession();
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(() => !window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  const video = useRef<HTMLVideoElement>(null);
  const clip = clips[index];

  useEffect(() => {
    const player = video.current;
    if (!player) return;
    let active = true;
    if (playing) void player.play().catch(() => {
      if (active) setPlaying(false);
    });
    else player.pause();
    return () => { active = false; };
  }, [index, playing]);

  function move(offset: number) {
    setIndex((i) => (i + offset + clips.length) % clips.length);
  }

  return (
    <main className="relative isolate flex min-h-svh flex-col overflow-hidden bg-[#101412] text-[#f8f5ee]">
      <video key={clip.name} ref={video} src={`/adoption/${clip.name}.mp4`} muted playsInline preload="metadata"
        poster={`/adoption/${clip.name}.jpg`} aria-label={clip.label}
        onEnded={() => move(1)} onError={() => setPlaying(false)}
        style={{ objectPosition: clip.position }}
        className="pointer-events-none absolute inset-0 -z-20 h-full w-full object-cover saturate-[.8]" />
      <div aria-hidden="true"
        className="pointer-events-none absolute inset-0 -z-10 bg-[linear-gradient(0deg,#0b100e_0%,#0b100eba_30%,#0b100e70_52%,transparent_80%,#0b100e70_100%)] sm:bg-[linear-gradient(90deg,#0b100eea_0%,#0b100eaa_40%,#0b100e1a_100%),linear-gradient(0deg,#0b100e_0%,#0b100e9c_18%,transparent_57%,#0b100e60_100%)]" />

      <header className="mx-auto flex w-full max-w-[100rem] items-center justify-between gap-4 px-6 py-7 sm:px-10 lg:px-16">
        <Link to="/" className="flex items-center gap-2.5 text-xl font-bold tracking-tight">
          <span className="grid size-10 place-items-center rounded-xl border border-white/20 bg-black/25 text-[#b6f1db] backdrop-blur-xl">
            <PawPrint aria-hidden="true" className="size-5" />
          </span>
          FurCast
        </Link>
        <Link to={session ? "/dashboard" : "/login"}
          className="rounded-full border border-white/20 bg-black/30 px-5 py-2.5 text-sm font-semibold backdrop-blur-xl transition-colors hover:bg-white/15 focus-visible:outline-2 focus-visible:outline-offset-4">
          {session ? "Dashboard" : "Sign in"}
        </Link>
      </header>

      <section className="mx-auto flex w-full max-w-[100rem] flex-1 flex-col items-start justify-end px-6 pb-12 pt-20 sm:px-10 sm:pb-16 lg:px-16">
        <h1 className="max-w-[12ch] text-balance text-[clamp(3rem,8vw,7.4rem)] font-semibold leading-[0.95] tracking-[-0.075em]">
          Help more animals find a home.
        </h1>
        <p className="mt-6 max-w-[28rem] text-pretty text-base leading-relaxed text-[#e0dcd2] sm:text-lg">
          Give your shelter one workspace for animal intake, adoption profiles, and predictions that support staff decisions.
        </p>
        <Link to={session ? "/dashboard" : USE_MOCK ? "/login" : "/register"}
          className="mt-8 inline-flex items-center gap-4 rounded-full bg-[#b6f1db] px-6 py-3.5 text-sm font-semibold text-[#142e26] transition-colors hover:bg-[#d3ffed] focus-visible:outline-2 focus-visible:outline-offset-4">
          {session ? "Open your workspace" : USE_MOCK ? "Open demo" : "Create a workspace"}
          <ArrowRight aria-hidden="true" className="size-4" />
        </Link>
      </section>

      <footer aria-label="Adoption videos"
        className="mx-auto grid w-full max-w-[100rem] grid-cols-[minmax(0,1fr)_auto] items-center gap-3 px-6 pb-6 sm:px-10 sm:pb-8 lg:px-16">
        <div className="flex min-h-14 flex-col justify-center" aria-live={playing ? "off" : "polite"}>
          <p className="text-sm font-medium text-[#eeeae1]">{clip.label}</p>
          <a href={clip.source} target="_blank" rel="noreferrer"
            className="mt-1 inline-block text-xs text-[#c4bfb3] underline underline-offset-2">
            Footage by {clip.credit}
          </a>
        </div>
        <div className="flex items-center gap-0.5 rounded-full border border-white/15 bg-black/25 p-1 backdrop-blur-xl">
          <button type="button" className={control} aria-label="Previous video" onClick={() => move(-1)}>
            <ChevronLeft aria-hidden="true" className="size-5" />
          </button>
          <button type="button" className={control} aria-label={playing ? "Pause video" : "Play video"} onClick={() => setPlaying(!playing)}>
            {playing ? <Pause aria-hidden="true" className="size-4" /> : <Play aria-hidden="true" className="size-4" />}
          </button>
          <button type="button" className={control} aria-label="Next video" onClick={() => move(1)}>
            <ChevronRight aria-hidden="true" className="size-5" />
          </button>
        </div>
      </footer>
    </main>
  );
}
