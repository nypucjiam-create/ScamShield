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
  Inbox,
  KeyRound,
  LifeBuoy,
  LogOut,
  Menu,
  MessagesSquare,
  ScanSearch,
  Settings,
  ShieldHalf,
  Users,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import { LOCALES, LOCALE_LABELS, useI18n, type Locale } from "@/lib/i18n";
import { useSession } from "@/lib/session";
import { MoodToggle, SoundToggle } from "./mood";
import { useGlide, usePageEnter } from "./motion";
import { cx, LinkButton, Spinner } from "./ui";

/* ------------------------------------------------------------------ brand */

/** The wordmark carries the product's own mark: the part that names the danger is underlined. */
export function Logo() {
  const { d, href } = useI18n();
  return (
    <Link href={href("/")} className="inline-flex min-h-11 items-center text-fg" aria-label={d.common.appName}>
      <span className="whitespace-nowrap text-lg font-bold leading-tight tracking-tight" aria-hidden>
        <span className="border-b-[3px] border-[color:var(--mark-danger-line)]">Scam</span>Shield KZ
      </span>
    </Link>
  );
}

/* ------------------------------------------------------------------ locale */

const ICON_BUTTON =
  "inline-flex size-11 shrink-0 cursor-pointer items-center justify-center rounded-full text-muted transition-colors hover:bg-surface-2 hover:text-fg";

export function LocaleSwitch() {
  const { locale, setLocale, d } = useI18n();
  return (
    <label className="relative inline-flex min-w-0 items-center">
      <span className="sr-only">{d.common.language}</span>
      <select
        value={locale}
        onChange={(e) => setLocale(e.target.value as Locale)}
        className="h-11 min-w-0 max-w-full cursor-pointer rounded-full bg-transparent px-3 text-sm font-medium text-muted transition-colors hover:bg-surface-2 hover:text-fg"
      >
        {LOCALES.map((l) => (
          <option key={l} value={l} lang={l} className="bg-surface text-fg">
            {LOCALE_LABELS[l]}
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
  const menu = useGlide<HTMLElement>();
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
    <header className="sticky top-0 z-30 border-b border-line bg-bg">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-3 focus:rounded focus:bg-surface focus:px-3 focus:py-2">
        {d.common.skip}
      </a>
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-4 sm:px-6">
        <Logo />
        <nav ref={menu} className="relative hidden items-center gap-0.5 xl:flex" aria-label={d.common.menu}>
          <span className="ss-glide ss-glide-line" aria-hidden />
          {links.map((x) => (
            <Link
              key={x.p}
              href={href(x.p)}
              className={cx("whitespace-nowrap rounded-lg px-3 py-2.5 transition-colors", active(x.p) ? "font-semibold text-fg" : "text-muted hover:text-fg")}
              aria-current={active(x.p) ? "page" : undefined}
              data-on={active(x.p) || undefined}
            >
              {x.l}
            </Link>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-1">
          <LocaleSwitch />
          <MoodToggle className="mood-sm max-md:hidden!" />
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
          <button type="button" className={cx(ICON_BUTTON, "xl:hidden")} onClick={() => setOpen((v) => !v)} aria-expanded={open} aria-label={d.common.menu}>
            {open ? <X className="size-5" aria-hidden /> : <Menu className="size-5" aria-hidden />}
          </button>
        </div>
      </div>
      {open ? (
        <nav className="ss-drop border-t border-line px-4 py-3 xl:hidden" aria-label={d.common.menu}>
          <ul className="space-y-1">
            {links.map((x) => (
              <li key={x.p}>
                <Link
                  href={href(x.p)}
                  onClick={() => setOpen(false)}
                  aria-current={active(x.p) ? "page" : undefined}
                  className={cx("-mx-2 flex min-h-11 items-center rounded-lg px-2 text-lg text-fg hover:bg-surface-2", active(x.p) && "font-semibold")}
                >
                  {x.l}
                </Link>
              </li>
            ))}
            <li className="flex items-center justify-between pt-2 md:hidden">
              <MoodToggle />
              <SoundToggle className="-mr-2" />
            </li>
            <li className="flex gap-2 pb-1 pt-3 sm:hidden">
              {me ? (
                <LinkButton href={href("/app")} className="flex-1">
                  {d.nav.openApp}
                </LinkButton>
              ) : (
                <>
                  <LinkButton href={href("/login")} variant="secondary" className="flex-1">
                    {d.common.signIn}
                  </LinkButton>
                  <LinkButton href={href("/register")} className="flex-1">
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
      <div className="mx-auto grid max-w-6xl grid-cols-2 gap-x-6 gap-y-10 px-4 py-12 sm:px-6 md:grid-cols-[2fr_1fr_1fr_1fr]">
        <div className="col-span-2 space-y-3 md:col-span-1">
          <Logo />
          <p className="text-muted">{d.common.tagline}</p>
          <p className="max-w-sm text-sm text-muted">{d.landing.disclaimer}</p>
        </div>
        {cols.map((c) => (
          <div key={c.h}>
            <p className="font-semibold text-fg">{c.h}</p>
            <ul className="mt-1 md:mt-2">
              {c.items.map(([p, l]) => (
                <li key={p}>
                  <Link href={href(p)} className="inline-flex min-h-11 items-center text-muted hover:text-fg hover:underline md:min-h-9">
                    {l}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="border-t border-line">
        <p className="mx-auto flex max-w-6xl flex-wrap justify-between gap-x-8 gap-y-1 px-4 py-5 text-sm text-muted sm:px-6">
          <span>© {new Date().getFullYear()} ScamShield KZ</span>
          <span>{d.help.urgentTitle} 102</span>
        </p>
      </div>
    </footer>
  );
}

/** The <main> of a page, which plays the page in on navigation. */
function PageMain({ path, index, first, className, children }: { path: string; index?: number; first?: boolean; className: string; children: React.ReactNode }) {
  const ref = usePageEnter<HTMLElement>(path, index, first);
  return (
    <main id="main" ref={ref} className={className}>
      {children}
    </main>
  );
}

export function MarketingShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() || "";
  return (
    <div className="flex min-h-dvh flex-col">
      <MarketingHeader />
      <PageMain path={pathname} className="ss-public flex-1 overflow-x-clip" first={false}>
        {children}
      </PageMain>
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
      <span className="mb-1 block text-sm text-muted">{d.nav.workspace}</span>
      <select
        value={orgId ?? ""}
        onChange={(e) => void selectOrg(e.target.value || null)}
        className="h-11 w-full cursor-pointer rounded-full border border-field bg-surface px-4 text-fg max-sm:text-base"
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

/** Says out loud which workspace is active, so an empty history or a different limit is never a surprise. */
function OrgBanner() {
  const { d, t } = useI18n();
  const { org, selectOrg } = useSession();
  if (!org) return null;
  return (
    <div className="mb-5 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-2xl border border-line bg-surface px-4 py-3 text-sm" role="status">
      <Building2 className="size-4 shrink-0 text-accent" aria-hidden />
      <p className="min-w-0 flex-1 text-fg">{t(d.nav.orgBanner, { name: org.name })}</p>
      <button type="button" onClick={() => void selectOrg(null)} className="min-h-11 cursor-pointer font-medium text-accent hover:underline sm:min-h-0">
        {d.nav.toPersonal}
      </button>
    </div>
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

function SideNav({ label, children }: { label: string; children: React.ReactNode }) {
  const ref = useGlide<HTMLElement>();
  return (
    <nav ref={ref} className="relative flex-1 overflow-y-auto px-2 py-1" aria-label={label}>
      <span className="ss-glide ss-glide-fill" aria-hidden />
      <div className="space-y-6">{children}</div>
    </nav>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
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

  // The menu answers the click at once; the page itself may take a moment to load.
  const [going, setGoing] = useState<string | null>(null);
  const [lastPath, setLastPath] = useState(pathname);
  if (lastPath !== pathname) {
    setLastPath(pathname);
    setOpen(false);
    setGoing(null);
  }

  if (loading || !me) {
    return (
      <div className="flex min-h-dvh items-center justify-center">
        <Spinner />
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
    { p: "/app/support", l: d.nav.support, icon: Inbox },
  ];
  const biz: NavItem[] = [
    { p: "/app/business", l: d.nav.business, icon: Building2, exact: true },
    ...(org ? [{ p: "/app/business/team", l: d.nav.team, icon: Users }, { p: "/app/business/api", l: d.nav.api, icon: KeyRound }] : []),
  ];
  const account: NavItem[] = [
    { p: "/app/billing", l: d.nav.billing, icon: CreditCard },
    { p: "/app/settings", l: d.nav.settings, icon: Settings },
    { p: "/help", l: d.nav.help, icon: LifeBuoy },
    ...(me.user.is_admin ? [{ p: "/admin", l: d.nav.admin, icon: ShieldHalf }] : []),
  ];

  const isActive = (x: NavItem) => (x.p === "/app/scan/url" ? pathname.includes("/app/scan/") : active(x.p, x.exact));
  const all = [...main, ...biz, ...account];
  const renderGroup = (items: NavItem[], label?: string) => (
    <div>
      {label ? <p className="mb-1 px-3 text-sm text-muted">{label}</p> : null}
      <ul className="space-y-0.5">
        {items.map((x) => {
          const here = isActive(x);
          const on = going ? going === x.p : here;
          const Icon = x.icon;
          return (
            <li key={x.p} className="ss-cascade" style={{ "--i": all.findIndex((y) => y.p === x.p) } as React.CSSProperties}>
              <Link
                href={href(x.p)}
                aria-current={here ? "page" : undefined}
                data-on={on || undefined}
                data-icon={x.p}
                onNavigate={() => setGoing(here ? null : x.p)}
                className={cx(
                  "ss-nav flex min-h-11 items-center gap-3 rounded-lg px-3 py-1.5 transition-colors lg:min-h-10",
                  on ? "font-semibold text-fg" : "text-muted hover:bg-surface-2/60 hover:text-fg",
                )}
              >
                <Icon className={cx("size-5 shrink-0", on && "text-accent")} />
                <span className="flex-1 leading-tight">{x.l}</span>
                {x.badge ? (
                  <span className="min-w-6 rounded-full bg-accent px-1.5 text-center text-sm font-semibold leading-6 tabular-nums text-accent-ink">{x.badge}</span>
                ) : null}
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );

  const sidebar = (
    <div className="flex h-full flex-col gap-5 py-4">
      <div className="px-5">
        <Logo />
      </div>
      <OrgSwitcher />
      <SideNav label={d.common.menu}>
        {renderGroup(main)}
        {renderGroup(biz)}
        {renderGroup(account, d.nav.settings)}
      </SideNav>
      <div className="flex items-center gap-3 border-t border-line px-4 pt-4">
        <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-accent font-semibold text-accent-ink" aria-hidden>
          {(me.user.full_name || me.user.email).trim().charAt(0).toUpperCase()}
        </span>
        <div className="min-w-0 flex-1 leading-snug">
          <p className="truncate font-medium text-fg" title={me.user.full_name || me.user.email}>
            {me.user.full_name || me.user.email}
          </p>
          <p className="truncate text-sm text-muted">
            {me.user.is_admin ? `${d.admin.roleAdmin}, ${me.plan.name}` : me.plan.name}
          </p>
        </div>
        <div className="-mr-2 flex items-center">
          <SoundToggle className="sm:hidden" />
          <button
            type="button"
            onClick={async () => {
              await logout();
              router.replace(href("/login"));
            }}
            className={ICON_BUTTON}
            aria-label={d.common.signOut}
            title={d.common.signOut}
          >
            <LogOut className="size-5" aria-hidden />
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
      <aside className="ss-rail sticky top-0 hidden h-dvh border-r border-line lg:block">{sidebar}</aside>
      <div className="min-w-0">
        <div className="flex items-center border-b border-line bg-surface px-4 py-2 lg:border-0 lg:bg-transparent lg:px-6 lg:pt-4 lg:pb-0">
          <div className="mr-auto lg:hidden">
            <Logo />
          </div>
          <div className="flex min-w-0 items-center lg:ml-auto">
            <LocaleSwitch />
            <MoodToggle className="mood-sm ml-1" />
            <SoundToggle className="ml-1 max-sm:hidden" />
          </div>
          <button type="button" className={cx(ICON_BUTTON, "-mr-2 ml-1 lg:hidden")} onClick={() => setOpen(true)} aria-label={d.common.menu} aria-expanded={open}>
            <Menu className="size-5" aria-hidden />
          </button>
        </div>
        {open ? (
          <div
            className="fixed inset-0 z-40 lg:hidden"
            role="dialog"
            aria-modal="true"
            aria-label={d.common.menu}
            onKeyDown={(e) => {
              if (e.key === "Escape") setOpen(false);
            }}
          >
            <button type="button" tabIndex={-1} className="ss-fade absolute inset-0 bg-black/60" onClick={() => setOpen(false)} aria-label={d.common.close} />
            <aside className="ss-rail ss-drawer absolute inset-y-0 left-0 w-72 max-w-[85vw] border-r border-line bg-surface">
              {sidebar}
              <button type="button" autoFocus className={cx(ICON_BUTTON, "absolute right-2 top-4")} onClick={() => setOpen(false)} aria-label={d.common.close}>
                <X className="size-5" aria-hidden />
              </button>
            </aside>
          </div>
        ) : null}
        <PageMain path={pathname} index={all.findIndex(isActive)} className="mx-auto w-full max-w-6xl overflow-x-clip px-4 py-6 sm:px-6 lg:px-10 lg:pt-4 lg:pb-10">
          <OrgBanner />
          {children}
        </PageMain>
      </div>
    </div>
  );
}

/** One raised card for the auth pages that are not sign-in or sign-up. Styles: auth.css. */
export function AuthShell({ title, text, children, footer }: { title: string; text?: string; children: React.ReactNode; footer?: React.ReactNode }) {
  return (
    <AuthFrame>
      <div className="nd-card nd-single">
        <h1 className="nd-title">{title}</h1>
        {text ? <p className="mt-3 text-center text-muted">{text}</p> : null}
        <div className="mt-8">{children}</div>
        {footer ? <div className="mt-8 border-t border-line pt-5 text-center text-muted">{footer}</div> : null}
      </div>
    </AuthFrame>
  );
}

/** Page chrome shared by every auth page: logo, language and theme above one centred card. */
export function AuthFrame({ children }: { children: React.ReactNode }) {
  return (
    <div className="nd">
      <div className="mx-auto flex w-full max-w-6xl items-center justify-between px-4 py-4 sm:px-6">
        <Logo />
        <div className="flex min-w-0 items-center gap-1">
          <LocaleSwitch />
          <MoodToggle className="mood-auth" />
          <SoundToggle className="max-sm:hidden" />
        </div>
      </div>
      <main id="main" className="flex flex-1 items-center justify-center px-4 pb-12 pt-2 sm:px-6">
        {children}
      </main>
    </div>
  );
}
