import { useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import {
  Building2,
  CalendarDays,
  ClipboardList,
  FileBarChart2,
  FolderKanban,
  KeyRound,
  Landmark,
  LayoutDashboard,
  LogOut,
  Menu,
  Network,
  Settings2,
  Users,
  X,
  type LucideIcon,
} from "lucide-react";
import { useAuth } from "../auth";
import { Button, ErrorNotice } from "./ui";

export function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <div className={`brand ${compact ? "compact" : ""}`}>
      <span className="brand-emblem">
        <Landmark size={compact ? 25 : 32} strokeWidth={1.6} />
      </span>
      <div>
        <strong>Scheme Monitoring System</strong>
        <span>South 24 Parganas</span>
      </div>
    </div>
  );
}
export function Layout() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<unknown>();
  const [leaving, setLeaving] = useState(false);
  const admin = user?.role === "ADMIN";
  const modules = new Set(user?.assignments.map((item) => item.module));
  const nav: ReadonlyArray<readonly [string, string, LucideIcon]> = admin
    ? ([
        ["/", "Dashboard", LayoutDashboard],
        ["/admin/departments", "Departments", Building2],
        ["/admin/units", "Reporting units", Network],
        ["/admin/schemes", "Schemes and parameters", Settings2],
        ["/admin/templates", "Form configurations", FolderKanban],
        ["/admin/periods", "Reporting periods", CalendarDays],
        ["/admin/reports", "Reports and exports", FileBarChart2],
        ["/admin/entries", "Entry records", ClipboardList],
        ["/admin/accounts", "User accounts", Users],
        ["/admin/assignments", "Assignments", ClipboardList],
      ] as const)
    : [
        ["/", "Dashboard", LayoutDashboard],
        ...(modules.has("SCHEMES")
          ? [["/entry/schemes", "Scheme data entry", ClipboardList] as const]
          : []),
        ...(modules.has("MAJOR_WORKS")
          ? [
              [
                "/entry/major-works",
                "Major Works entry",
                FolderKanban,
              ] as const,
              ["/projects", "Project register", Building2] as const,
            ]
          : []),
        ["/entries", "Saved entries", FileBarChart2] as const,
      ];
  const active = nav.find(([path]) =>
    path === "/"
      ? location.pathname === "/"
      : location.pathname.startsWith(path),
  );
  async function signOut() {
    setLeaving(true);
    try {
      await logout();
    } catch (error) {
      setError(error);
    } finally {
      setLeaving(false);
    }
  }
  return (
    <div className="app">
      <header className="masthead">
        <div className="masthead-left">
          <button
            className="icon-button mobile-menu"
            aria-label={open ? "Close navigation" : "Open navigation"}
            onClick={() => setOpen(!open)}
          >
            {open ? <X /> : <Menu />}
          </button>
          <Brand />
        </div>
        <div className="masthead-right">
          <span className="role-chip">
            {admin ? "District admin" : "Department user"}
          </span>
          <span className="avatar">
            {user?.username.slice(0, 2).toUpperCase()}
          </span>
          <div className="user-meta">
            <strong>{user?.username}</strong>
            <span>
              {admin
                ? "District administration"
                : user?.assignments[0]?.unit_name || "No active assignment"}
            </span>
          </div>
        </div>
      </header>
      <div className="app-grid">
        <aside className={`sidebar ${open ? "open" : ""}`}>
          <div className="nav-label">WORKSPACE</div>
          <nav aria-label="Main navigation">
            {nav.map(([path, label, Icon]) => (
              <NavLink
                key={path}
                to={path}
                end={path === "/"}
                onClick={() => setOpen(false)}
              >
                <Icon size={18} />
                <span>{label}</span>
              </NavLink>
            ))}
          </nav>
          <div className="nav-label secondary-nav">ACCOUNT</div>
          <nav>
            <NavLink to="/change-password" onClick={() => setOpen(false)}>
              <KeyRound size={18} />
              Change password
            </NavLink>
          </nav>
          <div className="sidebar-end">
            <p>
              District administration
              <br />
              <strong>South 24 Parganas</strong>
            </p>
            <Button variant="ghost" loading={leaving} onClick={signOut}>
              <LogOut size={17} />
              Sign out
            </Button>
          </div>
        </aside>
        {open && (
          <button
            className="nav-backdrop"
            aria-label="Close navigation"
            onClick={() => setOpen(false)}
          />
        )}
        <div className="main-column">
          <div className="breadcrumb">
            Workspace <span>/</span>{" "}
            {active?.[1] ||
              (location.pathname.includes("change-password")
                ? "Change password"
                : location.pathname.startsWith("/admin/forms/")
                  ? "Form configuration"
                  : "Entry details")}
          </div>
          <main id="main-content">
            <ErrorNotice error={error} />
            <Outlet />
          </main>
          <footer>
            Scheme Monitoring System · South 24 Parganas
            <span>District administration</span>
          </footer>
        </div>
      </div>
    </div>
  );
}
