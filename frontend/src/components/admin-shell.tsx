"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Building2, CreditCard, Cpu, Inbox, LayoutGrid, LogOut, RefreshCw, ScrollText, Settings, ShieldAlert, Tags, UserRound, Users } from "lucide-react";
import { useI18n } from "@/lib/i18n";
import { useSession } from "@/lib/session";
import { MoodToggle, SoundToggle } from "./mood";
import { useGlide } from "./motion";
import { LocaleSwitch, Logo } from "./shells";
import { LinkButton, Spinner } from "./ui";
import "./admin.css";

export const ADMIN_TABS = ["overview", "tickets", "users", "orgs", "subscriptions", "payments", "audit", "indicators", "settings", "models", "plans"] as const;
export type AdminTab = (typeof ADMIN_TABS)[number];

const ICONS: Record<AdminTab, React.ComponentType<{ className?: string }>> = {
  overview: LayoutGrid,
  tickets: Inbox,
  users: Users,
  orgs: Building2,
  subscriptions: RefreshCw,
  payments: CreditCard,
  audit: ScrollText,
  indicators: ShieldAlert,
  settings: Settings,
  models: Cpu,
  plans: Tags,
};

/** Only administrators get past this point. The API checks the role again on every request. */
export function AdminGuard({ children }: { children: React.ReactNode }) {
  const { d, href, locale } = useI18n();
  const { me, loading } = useSession();
  const router = useRouter();
  const pathname = usePathname() || "";
  useEffect(() => {
    if (!loading && !me) router.replace(`/${locale}/login?next=${encodeURIComponent(pathname)}`);
  }, [loading, me, router, locale, pathname]);
  if (loading || !me) {
    return (
      <div className="flex min-h-dvh items-center justify-center">
        <Spinner />
      </div>
    );
  }
  if (!me.user.is_admin) {
    return (
      <main className="flex min-h-dvh flex-col items-center justify-center gap-4 px-4 text-center">
        <h1 className="text-xl font-semibold text-fg">{d.errors.forbidden}</h1>
        <LinkButton href={href("/app")}>{d.nav.dashboard}</LinkButton>
      </main>
    );
  }
  return children;
}

/** On a phone the bar scrolls sideways: keep the open section in sight, without moving the page. */
function reveal(el: HTMLButtonElement | null) {
  const bar = el?.closest<HTMLElement>(".adm-bar");
  if (el && bar && bar.scrollWidth > bar.clientWidth) bar.scrollLeft = el.offsetLeft - bar.clientWidth / 2 + el.offsetWidth / 2;
}

export function AdminShell({ tab, onTab, children }: { tab: AdminTab; onTab: (t: AdminTab) => void; children: React.ReactNode }) {
  const { d, href } = useI18n();
  const { logout } = useSession();
  const router = useRouter();
  const [leaving, setLeaving] = useState(false);
  const bar = useGlide<HTMLDivElement>();

  async function leave() {
    setLeaving(true);
    await logout();
    router.replace(href("/login"));
  }

  return (
    <div className="adm">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-3 focus:z-50 focus:rounded focus:bg-surface focus:px-3 focus:py-2">
        {d.common.skip}
      </a>
      <div className="adm-bar" ref={bar}>
        <span className="ss-glide adm-glide" aria-hidden />
        <Link href={href("/")} className="adm-nav adm-logo" aria-label={d.common.appName}>
          <span className="text-lg font-bold leading-none tracking-tight" aria-hidden>
            <span className="border-b-[3px] border-[#f1b94a]">S</span>S
          </span>
        </Link>
        <nav className="adm-group" aria-label={d.admin.title}>
          {ADMIN_TABS.map((t) => {
            const Icon = ICONS[t];
            return (
              <button key={t} type="button" ref={tab === t ? reveal : undefined} className="adm-nav" onClick={() => onTab(t)} aria-current={tab === t ? "page" : undefined} data-on={tab === t || undefined} aria-label={d.admin.tabs[t]}>
                <Icon className="size-5" aria-hidden />
                <span className="adm-tip" aria-hidden>
                  {d.admin.tabs[t]}
                </span>
              </button>
            );
          })}
        </nav>
        <div className="adm-group">
          <Link href={href("/app")} className="adm-nav" aria-label={d.admin.userCabinet}>
            <UserRound className="size-5" aria-hidden />
            <span className="adm-tip" aria-hidden>
              {d.admin.userCabinet}
            </span>
          </Link>
          <button type="button" className="adm-nav" onClick={() => void leave()} disabled={leaving} aria-label={d.common.signOut}>
            <LogOut className="size-5" aria-hidden />
            <span className="adm-tip" aria-hidden>
              {d.common.signOut}
            </span>
          </button>
        </div>
      </div>
      <div className="adm-frame">
        <div className="adm-top">
          <div className="adm-home">
            <Logo />
          </div>
          <div className="flex min-w-0 items-center">
            <LocaleSwitch />
            <MoodToggle className="mood-sm ml-1" />
            <SoundToggle className="max-sm:hidden" />
          </div>
        </div>
        <main id="main">
          <div key={tab} className={tab === "overview" ? undefined : "adm-in"}>
            {children}
          </div>
        </main>
      </div>
    </div>
  );
}
