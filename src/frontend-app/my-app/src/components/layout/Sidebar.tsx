// src/components/layout/Sidebar.tsx
// Left navigation: brand, menu, user card at the bottom

import {
  LayoutGrid,
  PawPrint,
  Plus,
  ChartColumn,
  House,
  Ellipsis,
  type LucideIcon,
} from "lucide-react";
import { NavLink } from "react-router";

// ---------- Menu data ----------
// Menu items live in one array rendered with map; add or remove items here only
interface NavItemData {
  label: string;
  icon: LucideIcon;
  to: string; // route to navigate to
}

const navItems: NavItemData[] = [
  { label: "Dashboard", icon: LayoutGrid, to: "/" },
  { label: "New Intake", icon: Plus, to: "/intake/new" },
  { label: "Model Monitoring", icon: ChartColumn, to: "/monitoring" },
  { label: "Shelter Profile", icon: House, to: "/shelter" },
];

// ---------- Main component ----------
export default function Sidebar() {
  return (
    // flex-col: children stack vertically
    // w-64 = 256px wide; shrink-0 = never squeezed by the main area
    <aside className="flex w-64 shrink-0 flex-col bg-[#0F1A2B] px-4 py-6 text-slate-300">
      <ShelterBrand />

      <nav className="mt-10 flex flex-col gap-1">
        {navItems.map((item) => (
          <NavItem key={item.label} label={item.label} icon={item.icon} to={item.to} />
        ))}
      </nav>

      {/* mt-auto: pushes the user card to the bottom */}
      <div className="mt-auto">
        <UserCard name="Jessica Martinez" role="Staff Intake Lead" />
      </div>
    </aside>
  );
}

// ---------- Sub-components ----------
// Only used by Sidebar, so they live in this file for now

function ShelterBrand() {
  return (
    <div className="flex items-center gap-3 px-1">
      <div className="flex size-10 items-center justify-center rounded-xl bg-teal-500 text-white">
        <PawPrint className="size-5" />
      </div>
      <div>
        <div className="font-semibold text-white">Riverside Shelter</div>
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
    // end: only an exact "/" match is active, otherwise Dashboard would light up on every page
    <NavLink
      to={to}
      end={to === "/"}
      className={({ isActive }) =>
        "relative flex w-full items-center gap-3 rounded-lg px-4 py-3 text-left text-sm transition-colors " +
        (isActive ? "bg-white/5 font-medium text-teal-400" : "hover:bg-white/5 hover:text-white")
      }
    >
      {({ isActive }) => (
        <>
          <Icon className="size-5" />
          {label}
          {isActive && <span className="absolute right-3 h-5 w-1 rounded-full bg-teal-400" />}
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
  // "Jessica Martinez" → "JM"
  const initials = name
    .split(" ")
    .map((part) => part[0])
    .join("");

  return (
    <div className="flex items-center gap-3 rounded-xl bg-white/5 p-3">
      <div className="flex size-10 items-center justify-center rounded-full bg-teal-600 text-sm font-semibold text-white">
        {initials}
      </div>
      <div className="min-w-0 flex-1">
        <div className="truncate text-sm font-medium text-white">{name}</div>
        <div className="truncate text-xs text-slate-400">{role}</div>
      </div>
      <button type="button" aria-label="Account options" className="rounded p-1 text-slate-400 hover:bg-white/10 hover:text-white">
        <Ellipsis className="size-4" />
      </button>
    </div>
  );
}
