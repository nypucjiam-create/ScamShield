"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Bell,
  Building2,
  CreditCard,
  FileText,
  Gauge,
  History,
  KeyRound,
  LogOut,
  Menu,
  MessagesSquare,
  Moon,
  ScanSearch,
  Settings,
  ShieldHalf,
  Sun,
  Users,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import { LOCALES, LOCALE_LABELS, LOCALE_SHORT, useI18n, type Locale } from "@/lib/i18n";
import { useSession } from "@/lib/session";
import { cx, LinkButton, Spinner } from "./ui";

/* ------------------------------------------------------------------ brand */

export function Logo({ compact }: { compact?: boolean }) {
  const { d, href } = useI18n();
  return (
    <Link href={href("/")} className="flex items-center gap-2.5 text-fg" aria-label={d.common.appName}>
      <svg viewBox="0 0 32 32" className="size-8 shrink-0" aria-hidden>
        <path d="M16 2.5 4.5 7v8.2c0 7.1 4.8 12.6 11.5 14.3 6.7-1.7 11.5-7.2 11.5-14.3V7L16 2.5Z" fill="var(--surface-2)" stroke="var(--accent)" strokeWidth="1.6" />
        <rect x="9" y="17.5" width="3" height="2.2" rx="1" fill="var(--risk-low)" />
        <rect x="12.6" y="17.5" width="3" height="2.2" rx="1" fill="var(--risk-moderate)" />
        <rect x="16.2" y="17.5" width="3" height="2.2" rx="1" fill="var(--risk-suspicious)" />
        <rect x="19.8" y="17.5" width="3" height="2.2" rx="1" fill="var(--risk-high)" />
        <circle cx="20.8" cy="13" r="2.6" fill="var(--accent)" />
      </svg>
      {compact ? null : <span className="whitespace-nowrap font-display text-[15px] font-semibold tracking-tight">ScamShield KZ</span>}
    </Link>
  );
}

/* ------------------------------------------------------------------ theme + locale */

type Theme = "light" | "dark";

export function ThemeToggle() {
  const { d } = useI18n();
  const [theme, setTheme] = useState<Theme | null>(null);
  useEffect(() => {
    // Reads the theme the inline boot script applied to <html> before hydration.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setTheme((document.documentElement.dataset.theme as Theme) || "dark");
  }, []);
  const next: Theme = theme === "dark" ? "light" : "dark";
  return (
    <button
      type="button"
      onClick={() => {
        document.documentElement.dataset.theme = next;
        try {
          localStorage.setItem("ss_theme", next);
        } catch {
          /* ignore */
        }
        setTheme(next);
      }}
      className="inline-flex size-9 items-center justify-center rounded-lg text-muted transition hover:bg-surface-2 hover:text-fg"
      aria-label={`${d.common.theme}: ${theme === "dark" ? d.common.light : d.common.dark}`}
      title={d.common.theme}
    >
      {theme === "light" ? <Moon className="size-4" /> : <Sun className="size-4" />}
    </button>
  );
}

export function LocaleSwitch() {
  const { locale, setLocale, d } = useI18n();
  return (
    <label className="relative inline-flex items-center">
      <span className="sr-only">{d.common.language}</span>
      <select
        value={locale}
        onChange={(e) => setLocale(e.target.value as Locale)}
        className="h-9 cursor-pointer appearance-none rounded-lg bg-transparent px-2.5 text-sm font-medium text-muted transition hover:bg-surface-2 hover:text-fg focus:outline-none"
      >
        {LOCALES.map((l) => (
          <option key={l} value={l} lang={l} className="bg-surface text-fg">
            {LOCALE_SHORT[l]} · {LOCALE_LABELS[l]}
          </option>
        ))}
      </select>
    </label>
  );
}

/* ------------------------------------------------------------------ marketing */

function useNavActive() {
  const pathname = usePathname() || "/";
  const { locale } = useI18n();
  return (path: string, exact = false) => {
    const full = `/${locale}${path === "/" ? "" : path}`;
    return exact ? pathname === full : pathname === full || pathname.startsWith(`${full}/`);
  };
}

export function MarketingHeader() {
  const { d, href } = useI18n();
  const { me } = useSession();
  const active = useNavActive();
  const [open, setOpen] = useState(false);
  const links = [
    { p: "/tools", l: d.nav.tools },
    { p: "/features", l: d.nav.features },
    { p: "/pricing", l: d.nav.pricing },
    { p: "/help", l: d.nav.help },
    { p: "/about", l: d.nav.about },
  ];
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-bg/85 backdrop-blur">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-3 focus:rounded focus:bg-surface focus:px-3 focus:py-2">
        {d.common.skip}
      </a>
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-4 sm:px-6">
        <Logo />
        <nav className="hidden items-center gap-0.5 lg:flex" aria-label={d.common.menu}>
          {links.map((x) => (
            <Link
              key={x.p}
              href={href(x.p)}
              className={cx("whitespace-nowrap rounded-md px-3 py-2 text-sm transition", active(x.p) ? "text-fg" : "text-muted hover:text-fg")}
              aria-current={active(x.p) ? "page" : undefined}
            >
              {x.l}
            </Link>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-1">
          <LocaleSwitch />
          <ThemeToggle />
          <div className="ml-2 hidden items-center gap-2 sm:flex">
            {me ? (
              <LinkButton href={href("/app")} size="sm">
                {d.nav.openApp}
              </LinkButton>
            ) : (
              <>
                <LinkButton href={href("/login")} variant="ghost" size="sm">
                  {d.common.signIn}
                </LinkButton>
                <LinkButton href={href("/register")} size="sm">
                  {d.common.startFree}
                </LinkButton>
              </>
            )}
          </div>
          <button className="ml-1 inline-flex size-9 items-center justify-center rounded-lg text-muted lg:hidden" onClick={() => setOpen((v) => !v)} aria-expanded={open} aria-label={d.common.menu}>
            {open ? <X className="size-5" /> : <Menu className="size-5" />}
          </button>
        </div>
      </div>
      {open ? (
        <nav className="border-t border-line px-4 py-3 lg:hidden" aria-label={d.common.menu}>
          <ul className="space-y-1">
            {links.map((x) => (
              <li key={x.p}>
                <Link href={href(x.p)} onClick={() => setOpen(false)} className="block rounded-md px-3 py-2 text-fg hover:bg-surface-2">
                  {x.l}
                </Link>
              </li>
            ))}
            <li className="flex gap-2 pt-2">
              {me ? (
                <LinkButton href={href("/app")} size="sm">
                  {d.nav.openApp}
                </LinkButton>
              ) : (
                <>
                  <LinkButton href={href("/login")} variant="secondary" size="sm">
                    {d.common.signIn}
                  </LinkButton>
                  <LinkButton href={href("/register")} size="sm">
                    {d.common.startFree}
                  </LinkButton>
                </>
              )}
            </li>
          </ul>
        </nav>
      ) : null}
    </header>
  );
}

export function MarketingFooter() {
  const { d, href } = useI18n();
  const cols = [
    { h: d.nav.tools, items: [["/tools", d.nav.tools], ["/features", d.nav.features], ["/pricing", d.nav.pricing]] },
    { h: d.nav.help, items: [["/help", d.nav.help], ["/contact", d.nav.contact], ["/about", d.nav.about]] },
    { h: d.nav.terms, items: [["/privacy", d.nav.privacy], ["/terms", d.nav.terms]] },
  ];
  return (
    <footer className="mt-16 border-t border-line">
      <div className="mx-auto grid max-w-6xl gap-10 px-4 py-12 sm:px-6 md:grid-cols-[2fr_1fr_1fr_1fr]">
        <div className="space-y-3">
          <Logo />
          <p className="text-sm text-muted">{d.common.tagline}</p>
          <p className="max-w-sm text-xs text-muted">{d.landing.disclaimer}</p>
        </div>
        {cols.map((c) => (
          <div key={c.h}>
            <p className="text-sm font-medium text-fg">{c.h}</p>
            <ul className="mt-3 space-y-2 text-sm">
              {c.items.map(([p, l]) => (
                <li key={p}>
                  <Link href={href(p)} className="text-muted hover:text-fg">
                    {l}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="border-t border-line">
        <p className="mx-auto max-w-6xl px-4 py-5 text-xs text-muted sm:px-6">© {new Date().getFullYear()} ScamShield KZ · {d.help.urgentTitle} 102</p>
      </div>
    </footer>
  );
}

export function MarketingShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col">
      <MarketingHeader />
      <main id="main" className="flex-1">
        {children}
      </main>
      <MarketingFooter />
    </div>
  );
}

/* ------------------------------------------------------------------ app shell */

type NavItem = { p: string; l: string; icon: React.ComponentType<{ className?: string }>; exact?: boolean; badge?: number };

function OrgSwitcher() {
  const { d } = useI18n();
  const { me, orgId, selectOrg } = useSession();
  if (!me || me.organizations.length === 0) return null;
  return (
    <label className="block px-3">
      <span className="mb-1 block text-xs text-muted">{d.nav.workspace}</span>
      <select
        value={orgId ?? ""}
        onChange={(e) => void selectOrg(e.target.value || null)}
        className="h-9 w-full rounded-lg border border-line bg-surface-2 px-2 text-sm text-fg focus:border-accent focus:outline-none"
      >
        <option value="">{d.nav.personal}</option>
        {me.organizations.map((o) => (
          <option key={o.organization_id} value={o.organization_id}>
            {o.name}
          </option>
        ))}
      </select>
    </label>
  );
}

function useUnread(): number {
  const { me, orgId } = useSession();
  const pathname = usePathname();
  const [n, setN] = useState(0);
  useEffect(() => {
    if (!me) return;
    let alive = true;
    api<{ unread: number }>("/notifications", { query: { page_size: 1 } })
      .then((r) => alive && setN(r.unread ?? 0))
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [me, orgId, pathname]);
  return n;
}

export function AppShell({ children, admin }: { children: React.ReactNode; admin?: boolean }) {
  const { d, href, locale } = useI18n();
  const { me, loading, org, logout } = useSession();
  const router = useRouter();
  const pathname = usePathname() || "";
  const active = useNavActive();
  const unread = useUnread();
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!loading && !me) {
      router.replace(`/${locale}/login?next=${encodeURIComponent(pathname)}`);
    }
  }, [loading, me, router, locale, pathname]);

  const [lastPath, setLastPath] = useState(pathname);
  if (lastPath !== pathname) {
    setLastPath(pathname);
    setOpen(false);
  }

  if (loading || !me) {
    return (
      <div className="flex min-h-dvh items-center justify-center">
        <Spinner />
      </div>
    );
  }

  if (admin && !me.user.is_admin) {
    return (
      <div className="flex min-h-dvh flex-col items-center justify-center gap-4 px-4 text-center">
        <p className="font-display text-xl text-fg">{d.errors.forbidden}</p>
        <LinkButton href={href("/app")}>{d.nav.dashboard}</LinkButton>
      </div>
    );
  }

  const main: NavItem[] = [
    { p: "/app", l: d.nav.dashboard, icon: Gauge, exact: true },
    { p: "/app/scan/url", l: d.nav.check, icon: ScanSearch },
    { p: "/app/scans", l: d.nav.history, icon: History },
    { p: "/app/assistant", l: d.nav.assistant, icon: MessagesSquare },
    { p: "/app/reports", l: d.nav.reports, icon: FileText },
    { p: "/app/notifications", l: d.nav.notifications, icon: Bell, badge: unread },
  ];
  const biz: NavItem[] = [
    { p: "/app/business", l: d.nav.business, icon: Building2, exact: true },
    ...(org ? [{ p: "/app/business/team", l: d.nav.team, icon: Users }, { p: "/app/business/api", l: d.nav.api, icon: KeyRound }] : []),
  ];
  const account: NavItem[] = [
    { p: "/app/billing", l: d.nav.billing, icon: CreditCard },
    { p: "/app/settings", l: d.nav.settings, icon: Settings },
    ...(me.user.is_admin ? [{ p: "/admin", l: d.nav.admin, icon: ShieldHalf }] : []),
  ];

  const isActive = (x: NavItem) => (x.p === "/app/scan/url" ? pathname.includes("/app/scan/") : active(x.p, x.exact));
  const renderGroup = (items: NavItem[], label?: string) => (
    <div>
      {label ? <p className="mb-1 px-3 text-xs text-muted">{label}</p> : null}
      <ul className="space-y-0.5">
        {items.map((x) => {
          const on = isActive(x);
          const Icon = x.icon;
          return (
            <li key={x.p}>
              <Link
                href={href(x.p)}
                aria-current={on ? "page" : undefined}
                className={cx(
                  "flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition",
                  on ? "bg-accent-soft font-medium text-fg" : "text-muted hover:bg-surface-2 hover:text-fg",
                )}
              >
                <Icon className={cx("size-4", on && "text-accent")} />
                <span className="flex-1">{x.l}</span>
                {x.badge ? <span className="rounded-full bg-accent px-1.5 text-[11px] font-semibold text-accent-ink tabular-nums">{x.badge}</span> : null}
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );

  const sidebar = (
    <div className="flex h-full flex-col gap-6 py-5">
      <div className="px-4">
        <Logo />
      </div>
      <OrgSwitcher />
      <nav className="flex-1 space-y-6 overflow-y-auto px-2" aria-label={d.common.menu}>
        {renderGroup(main)}
        {renderGroup(biz)}
        {renderGroup(account, d.nav.settings)}
      </nav>
      <div className="space-y-3 border-t border-line px-4 pt-4">
        <div className="min-w-0">
          <p className="truncate text-sm font-medium text-fg">{me.user.full_name || me.user.email}</p>
          <p className="truncate text-xs text-muted">
            {me.plan.name}
            {org ? ` · ${org.name}` : ""}
          </p>
        </div>
        <div className="flex items-center gap-1">
          <LocaleSwitch />
          <ThemeToggle />
          <button
            onClick={async () => {
              await logout();
              router.replace(href("/login"));
            }}
            className="ml-auto inline-flex size-9 items-center justify-center rounded-lg text-muted hover:bg-surface-2 hover:text-fg"
            aria-label={d.common.signOut}
            title={d.common.signOut}
          >
            <LogOut className="size-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[16rem_minmax(0,1fr)]">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-3 focus:z-50 focus:rounded focus:bg-surface focus:px-3 focus:py-2">
        {d.common.skip}
      </a>
      <aside className="sticky top-0 hidden h-dvh border-r border-line bg-surface/60 lg:block">{sidebar}</aside>
      <div className="flex items-center justify-between border-b border-line px-4 py-3 lg:hidden">
        <Logo />
        <button className="inline-flex size-9 items-center justify-center rounded-lg text-muted" onClick={() => setOpen(true)} aria-label={d.common.menu} aria-expanded={open}>
          <Menu className="size-5" />
        </button>
      </div>
      {open ? (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true">
          <button className="absolute inset-0 bg-black/60" onClick={() => setOpen(false)} aria-label={d.common.close} />
          <aside className="absolute inset-y-0 left-0 w-72 border-r border-line bg-surface">{sidebar}</aside>
        </div>
      ) : null}
      <main id="main" className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-6 lg:px-10 lg:py-10">
        {children}
      </main>
    </div>
  );
}

/** Centered card layout for auth pages. */
export function AuthShell({ title, text, children, footer }: { title: string; text?: string; children: React.ReactNode; footer?: React.ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col">
      <div className="mx-auto flex w-full max-w-6xl items-center justify-between px-4 py-4 sm:px-6">
        <Logo />
        <div className="flex items-center gap-1">
          <LocaleSwitch />
          <ThemeToggle />
        </div>
      </div>
      <main id="main" className="flex flex-1 items-start justify-center px-4 pb-16 pt-6 sm:pt-12">
        <div className="w-full max-w-md">
          <h1 className="font-display text-2xl font-semibold text-fg">{title}</h1>
          {text ? <p className="mt-2 text-muted">{text}</p> : null}
          <div className="mt-6 rounded-2xl border border-line bg-surface p-6 shadow-panel">{children}</div>
          {footer ? <div className="mt-5 text-sm text-muted">{footer}</div> : null}
        </div>
      </main>
    </div>
  );
}
