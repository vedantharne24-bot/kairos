import { useQuery } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import {
  Bell,
  BookOpen,
  Building2,
  CalendarCheck,
  Cpu,
  Database,
  FileText,
  LayoutDashboard,
  LogOut,
  Menu,
  ScanSearch,
  School,
  SlidersHorizontal,
  TrendingUp,
  UserRound,
  Users,
  X,
  type LucideIcon,
} from "lucide-react";
import { useState } from "react";
import { Link, NavLink, useLocation, useNavigate, useOutlet } from "react-router-dom";
import { Logo } from "@/components/brand/Logo";
import { ThemeToggle } from "@/components/ui/ThemeToggle";
import { useAuth } from "@/context/AuthContext";
import { alertApi } from "@/services/endpoints";
import { cn } from "@/utils/cn";

interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  end?: boolean;
  mobile?: boolean;
}

const NAV: Record<"student" | "faculty" | "admin", NavItem[]> = {
  student: [
    { to: "/app", label: "Overview", icon: LayoutDashboard, end: true, mobile: true },
    { to: "/app/insight", label: "Insight", icon: ScanSearch, mobile: true },
    { to: "/app/plan", label: "Study plan", icon: CalendarCheck, mobile: true },
    { to: "/app/data", label: "Academic data", icon: Database, mobile: true },
    { to: "/app/progress", label: "Progress", icon: TrendingUp },
    { to: "/app/alerts", label: "Alerts", icon: Bell },
    { to: "/app/reports", label: "Reports", icon: FileText },
    { to: "/app/profile", label: "Profile", icon: UserRound },
  ],
  faculty: [
    { to: "/faculty", label: "Class overview", icon: LayoutDashboard, end: true, mobile: true },
    { to: "/faculty/subjects", label: "Subjects", icon: BookOpen, mobile: true },
    { to: "/faculty/students", label: "Students", icon: Users, mobile: true },
  ],
  admin: [
    { to: "/admin", label: "Thresholds", icon: SlidersHorizontal, end: true, mobile: true },
    { to: "/admin/classes", label: "Classes & access", icon: School, mobile: true },
    { to: "/admin/models", label: "Models", icon: Cpu, mobile: true },
    { to: "/admin/integration", label: "College sync", icon: Building2, mobile: true },
  ],
};

const AREA_LABEL = { student: "Student", faculty: "Faculty", admin: "Administrator" };

/**
 * Renders the route element captured when this page first mounted. During an exit animation the
 * outgoing container keeps showing its own page instead of re-rendering the new route (which would
 * mount the incoming page twice and drop any input typed into the first instance).
 */
function FrozenOutlet() {
  const outlet = useOutlet();
  const [frozen] = useState(outlet);
  return frozen;
}

function NavList({ items, onNavigate, unread }: { items: NavItem[]; onNavigate?: () => void; unread: number }) {
  return (
    <nav aria-label="Main" className="flex flex-col gap-0.5">
      {items.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.end}
          onClick={onNavigate}
          className={({ isActive }) =>
            cn(
              "group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-[14px] transition-colors",
              isActive ? "bg-surface-2 font-medium text-ink" : "text-muted hover:bg-surface-2/60 hover:text-ink",
            )
          }
        >
          {({ isActive }) => (
            <>
              {isActive && (
                <motion.span layoutId="nav-indicator" className="absolute inset-y-2 left-0 w-[3px] rounded-full bg-signal-line" transition={{ type: "spring", stiffness: 500, damping: 40 }} />
              )}
              <item.icon className={cn("size-[18px]", isActive ? "text-signal-line" : "text-faint group-hover:text-muted")} aria-hidden />
              <span className="flex-1">{item.label}</span>
              {item.label === "Alerts" && unread > 0 && (
                <span className="numeric rounded-full bg-ember px-1.5 py-0.5 text-[10px] font-semibold text-white">{unread}</span>
              )}
            </>
          )}
        </NavLink>
      ))}
    </nav>
  );
}

export function AppShell({ area }: { area: "student" | "faculty" | "admin" }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [moreOpen, setMoreOpen] = useState(false);
  const items = NAV[area];
  const { data: alertCount } = useQuery({
    queryKey: ["alerts", "count"],
    queryFn: alertApi.count,
    enabled: area === "student",
    refetchInterval: 60_000,
  });
  const unread = alertCount?.unread ?? 0;

  const signOut = async () => {
    await logout();
    navigate("/login");
  };

  const initials = (user?.full_name ?? "?")
    .split(" ")
    .filter((p) => !p.startsWith("Prof"))
    .map((p) => p[0])
    .slice(0, 2)
    .join("");

  return (
    <div className="relative min-h-dvh">
      <div className="graph-paper pointer-events-none fixed inset-0 opacity-60" aria-hidden />
      <div className="pointer-events-none fixed inset-x-0 top-0 h-72 bg-[radial-gradient(ellipse_at_top,var(--k-glow),transparent_70%)]" aria-hidden />
      <a href="#main" className="sr-only z-50 rounded-lg bg-signal px-3 py-2 text-signal-ink focus:not-sr-only focus:fixed focus:left-4 focus:top-4">
        Skip to content
      </a>

      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[248px] flex-col border-r border-line bg-bg-elevated/85 px-4 py-5 backdrop-blur-xl lg:flex">
        <Link to={NAV[area][0].to} className="mb-8 px-2" aria-label="Kairos home">
          <Logo />
        </Link>
        <p className="eyebrow mb-2 px-3">{AREA_LABEL[area]}</p>
        <NavList items={items} unread={unread} />
        <div className="mt-auto space-y-3">
          <Link to="/model" className="block rounded-xl border border-line px-3 py-2.5 text-[12px] text-muted transition-colors hover:border-line-strong hover:text-ink">
            <span className="eyebrow block text-[10px]">Transparency</span>
            How the model works â†’
          </Link>
          <div className="flex items-center gap-3 rounded-2xl border border-line bg-surface px-3 py-2.5">
            <span className="grid size-9 shrink-0 place-items-center rounded-full bg-signal font-mono text-[12px] font-semibold text-signal-ink">{initials}</span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-[13px] font-medium text-ink">{user?.full_name}</span>
              <span className="block truncate text-[11px] text-faint">{user?.email}</span>
            </span>
            <button onClick={signOut} aria-label="Sign out" className="rounded-lg p-1.5 text-faint hover:bg-surface-2 hover:text-ember">
              <LogOut className="size-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Top bar */}
      <header className="sticky top-0 z-20 border-b border-line bg-bg/75 backdrop-blur-xl lg:ml-[248px]">
        <div className="mx-auto flex h-16 max-w-[1400px] items-center gap-3 px-4 sm:px-6 lg:px-10">
          <Link to={NAV[area][0].to} className="lg:hidden" aria-label="Kairos home">
            <Logo compact />
          </Link>
          <p className="eyebrow hidden sm:block">
            {AREA_LABEL[area]} workspace <span className="text-faint">/</span>{" "}
            <span className="text-ink">{items.find((i) => (i.end ? location.pathname === i.to : location.pathname.startsWith(i.to)))?.label ?? ""}</span>
          </p>
          <div className="ml-auto flex items-center gap-2">
            {area === "student" && (
              <Link
                to="/app/alerts"
                className="relative grid size-9 place-items-center rounded-full border border-line text-muted transition-colors hover:border-line-strong hover:text-ink"
                aria-label={`Alerts${unread ? `, ${unread} unread` : ""}`}
              >
                <Bell className="size-4" />
                {unread > 0 && (
                  <span className="absolute -right-0.5 -top-0.5 grid min-w-4 place-items-center rounded-full bg-ember px-1 font-mono text-[9px] font-bold text-white">
                    {unread}
                  </span>
                )}
              </Link>
            )}
            <ThemeToggle />
            <button onClick={signOut} className="hidden rounded-full border border-line px-3 py-1.5 text-[13px] text-muted hover:text-ink sm:block lg:hidden">
              Sign out
            </button>
          </div>
        </div>
      </header>

      <main id="main" className="relative lg:ml-[248px]">
        <div className="mx-auto max-w-[1400px] px-4 pb-28 pt-6 sm:px-6 lg:px-10 lg:pb-16 lg:pt-8">
          <AnimatePresence mode="wait">
            <motion.div
              key={location.pathname}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.28, ease: [0.16, 1, 0.3, 1] }}
            >
              <FrozenOutlet />
            </motion.div>
          </AnimatePresence>
        </div>
      </main>

      {/* Mobile tab bar */}
      <nav aria-label="Primary" className="fixed inset-x-3 bottom-3 z-30 flex items-center justify-around rounded-[22px] border border-line-strong bg-surface/90 px-2 py-1.5 shadow-[var(--shadow-lift)] backdrop-blur-xl lg:hidden">
        {items.filter((i) => i.mobile).map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            className={({ isActive }) => cn("flex flex-1 flex-col items-center gap-0.5 rounded-2xl py-1.5 text-[10px] transition-colors", isActive ? "text-signal-line" : "text-faint")}
          >
            <item.icon className="size-5" aria-hidden />
            {item.label.split(" ")[0]}
          </NavLink>
        ))}
        {items.length > items.filter((i) => i.mobile).length && (
          <button onClick={() => setMoreOpen(true)} className="flex flex-1 flex-col items-center gap-0.5 py-1.5 text-[10px] text-faint" aria-label="More pages">
            <span className="relative">
              <Menu className="size-5" aria-hidden />
              {unread > 0 && <span className="absolute -right-1 -top-1 size-2 rounded-full bg-ember" />}
            </span>
            More
          </button>
        )}
      </nav>

      <AnimatePresence>
        {moreOpen && (
          <motion.div className="fixed inset-0 z-40 lg:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <div className="absolute inset-0 bg-black/40" onClick={() => setMoreOpen(false)} />
            <motion.div
              initial={{ y: "100%" }}
              animate={{ y: 0 }}
              exit={{ y: "100%" }}
              transition={{ type: "spring", stiffness: 380, damping: 36 }}
              className="absolute inset-x-0 bottom-0 rounded-t-[28px] border-t border-line-strong bg-bg-elevated p-5 pb-8"
              role="dialog"
              aria-label="More pages"
            >
              <div className="mb-4 flex items-center justify-between">
                <Logo />
                <button onClick={() => setMoreOpen(false)} aria-label="Close menu" className="rounded-full p-2 text-muted">
                  <X className="size-5" />
                </button>
              </div>
              <NavList items={items} unread={unread} onNavigate={() => setMoreOpen(false)} />
              <div className="mt-4 flex gap-2">
                <Link to="/model" onClick={() => setMoreOpen(false)} className="flex-1 rounded-xl border border-line px-3 py-2.5 text-center text-[13px] text-muted">
                  Model card
                </Link>
                <button onClick={signOut} className="flex-1 rounded-xl border border-ember/30 px-3 py-2.5 text-[13px] text-ember">
                  Sign out
                </button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
