import clsx from "clsx";
import {
  Activity, BarChart3, Bot, Database, FolderKanban, FolderUp, Gauge, Handshake, Map as MapIcon, Network, Siren,
} from "lucide-react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useApi } from "../lib/api";
import { fmtMonth } from "../lib/format";
import type { Health } from "../lib/types";

const NAV = [
  { to: "/", label: "Portfolio overview", icon: Gauge, end: true },
  { to: "/warnings", label: "Early warnings", icon: Siren },
  { to: "/projects", label: "Projects", icon: FolderKanban },
  { to: "/map", label: "Geographic view", icon: MapIcon },
  { to: "/intelligence", label: "Portfolio intelligence", icon: Network },
  { to: "/interventions", label: "Interventions", icon: Handshake },
  { to: "/assistant", label: "PRISM assistant", icon: Bot },
  { to: "/models", label: "Model benchmark", icon: BarChart3 },
  { to: "/trust", label: "Data trust", icon: Database },
  { to: "/data", label: "Data sources", icon: FolderUp },
];

export function Layout() {
  const { data: health } = useApi<Health>("/health", { refetchInterval: 30_000 });
  const navigate = useNavigate();
  return (
    <div className="flex h-full">
      <aside className="hidden w-60 shrink-0 flex-col bg-brand-900 text-slate-200 md:flex">
        <div className="flex items-center gap-2.5 px-5 py-5">
          <img src="/favicon.svg" className="h-8 w-8" alt="" />
          <div>
            <div className="text-sm font-bold tracking-wide text-white">PAIMANA PRISM</div>
            <div className="text-[11px] text-slate-400">Predictive Risk Intelligence</div>
          </div>
        </div>
        <nav className="flex-1 space-y-0.5 px-3">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end}
              className={({ isActive }) => clsx("flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm",
                isActive ? "bg-white/10 font-medium text-white" : "text-slate-300 hover:bg-white/5 hover:text-white")}>
              <Icon className="h-4 w-4" /> {label}
            </NavLink>
          ))}
        </nav>
        <NavLink to="/data" className={clsx("mx-3 mb-3 rounded-lg px-3 py-2 text-xs",
          health?.data_source === "real" ? "bg-green-500/15 text-green-200" : "bg-amber-400/15 text-amber-200")}>
          {health?.data_source === "real" ? "● Real PAIMANA data" : "● Synthetic demo data — load real data"}
        </NavLink>
        <div className="space-y-1.5 border-t border-white/10 px-5 py-4 text-[11px] text-slate-400">
          <div className="flex items-center gap-1.5"><Activity className="h-3 w-3" /> Data as of {fmtMonth(health?.as_of)}</div>
          <div className="flex items-center gap-1.5">
            <span className={clsx("h-2 w-2 rounded-full", health?.llm?.available ? "bg-green-400" : "bg-slate-500")} />
            {health?.llm?.available ? `Local LLM: ${health.llm.model}` : "LLM offline · grounded templates"}
          </div>
          <div>MoSPI · IPMD · SIH 26103</div>
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-slate-200 bg-white px-4 py-2 md:hidden">
          <img src="/favicon.svg" className="h-6 w-6" alt="" />
          <span className="font-semibold">PAIMANA PRISM</span>
          <select className="input ml-auto" onChange={(e) => e.target.value && navigate(e.target.value)} value="">
            <option value="">Navigate…</option>
            {NAV.map((n) => <option key={n.to} value={n.to}>{n.label}</option>)}
          </select>
        </header>
        <main className="min-w-0 flex-1 overflow-y-auto p-4 md:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
