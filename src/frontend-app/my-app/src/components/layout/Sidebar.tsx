// src/components/layout/Sidebar.tsx
// Left navigation: brand, menu, user card at the bottom

import {
  LayoutGrid,
  PawPrint,
  Plus,
  ChartColumn,
  House,
  Ellipsis,
  LogOut,
  Users,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { NavLink, useNavigate } from "react-router";
import { logout } from "@/services/api";
import { useSession } from "@/lib/session";

// ---------- Menu data ----------
// Menu items live in one array rendered with map; add or remove items here only
interface NavItemData {
  label: string;
  icon: LucideIcon;
  to: string; // route to navigate to
}

const navItems: NavItemData[] = [
  { label: "Dashboard", icon: LayoutGrid, to: "/dashboard" },
  { label: "New Intake", icon: Plus, to: "/intake/new" },
  { label: "Model Monitoring", icon: ChartColumn, to: "/monitoring" },
  { label: "Shelter Profile", icon: House, to: "/shelter" },
  { label: "Workspace", icon: Users, to: "/workspace" },
];

// ---------- Main component ----------
export default function Sidebar() {
  const session = useSession();
  return (
    // flex-col: children stack vertically
    // w-64 = 256px wide; shrink-0 = never squeezed by the main area
    <aside className="flex w-64 shrink-0 flex-col bg-[#151b17] px-4 py-6 text-[#d1cec2]">
      <ShelterBrand name={session?.staff.organizationName || "FurCast"} />

      <nav className="mt-10 flex flex-col gap-1">
        {navItems.map((item) => (
          <NavItem key={item.label} label={item.label} icon={item.icon} to={item.to} />
        ))}
      </nav>

      {/* mt-auto: pushes the user card to the bottom */}
      <div className="mt-auto">
        {session && <UserCard name={session.staff.name} role={session.staff.role} />}
      </div>
    </aside>
  );
}

// ---------- Sub-components ----------
// Only used by Sidebar, so they live in this file for now

function ShelterBrand({ name }: { name: string }) {
  return (
    <div className="flex items-center gap-3 px-1">
      <div className="flex size-10 items-center justify-center rounded-xl border border-white/15 bg-white/10 text-[#b6f1db]">
        <PawPrint className="size-5" />
      </div>
      <div>
        <div className="break-words font-semibold text-white [overflow-wrap:anywhere]">{name}</div>
        <div className="text-xs text-slate-400">Intake Portal</div>
      </div>
    </div>
  );
}

interface NavItemProps {
  label: string;
  icon: LucideIcon;
  to: string;
}

function NavItem({ label, icon: Icon, to }: NavItemProps) {
  return (
    // NavLink knows whether it points to the current page
    // className and children can be functions; isActive tells whether the link is active
    <NavLink
      to={to}
      end={to === "/dashboard"}
      className={({ isActive }) =>
        "relative flex w-full items-center gap-3 rounded-lg px-4 py-3 text-left text-sm transition-colors " +
        (isActive ? "bg-white/8 font-medium text-[#b6f1db]" : "hover:bg-white/5 hover:text-white")
      }
    >
      {({ isActive }) => (
        <>
          <Icon className="size-5" />
          {label}
          {isActive && <span className="absolute right-3 h-5 w-1 rounded-full bg-[#b6f1db]" />}
        </>
      )}
    </NavLink>
  );
}

interface UserCardProps {
  name: string;
  role: string;
}

function UserCard({ name, role }: UserCardProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();

  // Close the menu on an outside click or Escape
  useEffect(() => {
    if (!menuOpen) return;
    const onDown = (e: MouseEvent) => !menuRef.current?.contains(e.target as Node) && setMenuOpen(false);
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setMenuOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [menuOpen]);

  async function handleSignOut() {
    setMenuOpen(false);
    await logout().catch(() => undefined); // signed out locally even if the server call fails
    navigate("/login", { replace: true });
  }

  // "Jessica Martinez" → "JM"
  const initials = name
    .split(" ")
    .map((part) => part[0])
    .join("");

  return (
    <div ref={menuRef} className="relative flex items-center gap-3 rounded-xl bg-white/5 p-3">
      <div className="flex size-10 items-center justify-center rounded-full bg-[#b6f1db] text-sm font-semibold text-[#173f35]">
        {initials}
      </div>
      <div className="min-w-0 flex-1">
        <div className="truncate text-sm font-medium text-white">{name}</div>
        <div className="truncate text-xs text-slate-400">{role}</div>
      </div>
      <button
        type="button"
        aria-label="Account options"
        aria-haspopup="menu"
        aria-expanded={menuOpen}
        onClick={() => setMenuOpen(!menuOpen)}
        className="rounded p-1 text-slate-400 hover:bg-white/10 hover:text-white"
      >
        <Ellipsis className="size-4" />
      </button>
      {menuOpen && (
        <div role="menu" className="absolute bottom-full right-0 mb-2 w-44 rounded-lg border border-white/10 bg-[#222923] py-1 shadow-lg">
          <button
            type="button"
            role="menuitem"
            onClick={() => void handleSignOut()}
            className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm text-slate-200 hover:bg-white/10"
            autoFocus
          >
            <LogOut className="size-4" />
            Sign out
          </button>
        </div>
      )}
    </div>
  );
}
