import {
  Building2,
  CalendarDays,
  ChevronLeft,
  ClipboardList,
  Home,
  LayoutDashboard,
  LayoutGrid,
  Menu,
  ReceiptText,
  Settings,
  UserPlus,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { api } from "../api";
import { useApp } from "../app";
import { haptic, tg } from "../tg";
import { Logo } from "./Logo";

interface NavItem {
  path: string;
  label: string;
  icon: LucideIcon;
  badge?: number;
  mobile?: boolean;
}

export interface Counts {
  receipts: number;
  requests: number;
  orders_review: number;
}

function useCounts(enabled: boolean, pathname: string) {
  const [counts, setCounts] = useState<Counts>({ receipts: 0, requests: 0, orders_review: 0 });
  useEffect(() => {
    if (!enabled) return;
    api.get<Counts>("/api/admin/counts").then(setCounts).catch(() => undefined);
  }, [enabled, pathname]);
  return counts;
}

function isRoot(path: string, items: NavItem[]) {
  return items.some((i) => i.path === path) || path === "/settings" || path === "/more";
}

export function Layout({ title, children, actions }: { title?: string; children: ReactNode; actions?: ReactNode }) {
  const { me, t } = useApp();
  const nav = useNavigate();
  const { pathname } = useLocation();
  const admin = me?.role === "main_admin";
  const counts = useCounts(admin, pathname);

  const items: NavItem[] = admin
    ? [
        { path: "/", label: t("nav.dashboard"), icon: LayoutDashboard, mobile: true },
        { path: "/companies", label: t("nav.companies"), icon: Building2, mobile: true },
        { path: "/orders", label: t("nav.orders"), icon: ClipboardList, badge: counts.orders_review, mobile: true },
        { path: "/receipts", label: t("nav.receipts"), icon: ReceiptText, badge: counts.receipts, mobile: true },
        { path: "/requests", label: t("nav.requests"), icon: UserPlus, badge: counts.requests },
        { path: "/calendar", label: t("nav.calendar"), icon: CalendarDays },
        { path: "/settings", label: t("nav.settings"), icon: Settings },
      ]
    : [
        { path: "/", label: t("nav.home"), icon: Home, mobile: true },
        { path: "/services", label: t("nav.services"), icon: LayoutGrid, mobile: true },
        { path: "/orders", label: t("nav.orders"), icon: ClipboardList, mobile: true },
        { path: "/calendar", label: t("nav.calendar"), icon: CalendarDays, mobile: true },
        { path: "/settings", label: t("nav.settings"), icon: Settings },
      ];
  const mobileItems = items.filter((i) => i.mobile);
  if (admin) mobileItems.push({ path: "/more", label: t("nav.more"), icon: Menu, badge: counts.requests });

  const root = isRoot(pathname, items);

  // Telegram's native back button on nested screens
  useEffect(() => {
    if (!tg) return;
    const back = () => nav(-1);
    if (root) tg.BackButton.hide();
    else {
      tg.BackButton.show();
      tg.BackButton.onClick(back);
    }
    return () => tg!.BackButton.offClick(back);
  }, [root, nav]);

  const go = (path: string) => {
    haptic();
    nav(path);
  };
  const active = (path: string) => (path === "/" ? pathname === "/" : pathname.startsWith(path));

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="sidebar-logo">
          <Logo size={30} />
        </div>
        <nav>
          {items.map((i) => (
            <button key={i.path} className={`side-item ${active(i.path) ? "active" : ""}`} onClick={() => go(i.path)}>
              <i.icon size={20} strokeWidth={1.8} />
              <span>{i.label}</span>
              {!!i.badge && <span className="count">{i.badge}</span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-user">
          <div className="avatar">{admin ? "DS" : (me?.company?.name || "?").slice(0, 2).toUpperCase()}</div>
          <div>
            <div className="strong">{admin ? t("common.main_admin") : me?.company?.name}</div>
            <div className="small">{admin ? "DarkSpace" : t("common.company_admin")}</div>
          </div>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          {!root && !tg && (
            <button className="icon-btn on-dark" onClick={() => nav(-1)} aria-label="back">
              <ChevronLeft size={22} />
            </button>
          )}
          {root && pathname === "/" ? (
            <span className="topbar-logo">
              <Logo size={26} />
            </span>
          ) : (
            <h1>{title}</h1>
          )}
          <div className="topbar-actions">
            {actions}
            {!admin && pathname !== "/settings" && (
              <button className="icon-btn on-dark mobile-only" onClick={() => go("/settings")} aria-label="settings">
                <Settings size={20} />
              </button>
            )}
          </div>
        </header>
        {title && <h1 className="page-title desktop-only">{title}</h1>}
        <main className="content">{children}</main>
      </div>

      <nav className="tabbar">
        {mobileItems.map((i) => (
          <button key={i.path} className={active(i.path) ? "active" : ""} onClick={() => go(i.path)}>
            <span className="tab-icon">
              <i.icon size={22} strokeWidth={1.8} />
              {!!i.badge && <span className="dot">{i.badge}</span>}
            </span>
            <span>{i.label}</span>
          </button>
        ))}
      </nav>
    </div>
  );
}

/** Minimal frame for guest / blocked screens (no navigation). */
export function Bare({ children }: { children: ReactNode }) {
  return (
    <div className="bare">
      <header className="bare-head">
        <Logo size={30} />
      </header>
      <main className="bare-content">{children}</main>
    </div>
  );
}
