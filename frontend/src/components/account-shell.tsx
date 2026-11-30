"use client";
import Link from "next/link";
import { Gamepad2, LogOut, UserRound } from "lucide-react";
import { usePathname } from "next/navigation";
import { createContext, useContext, useEffect, useRef, useState } from "react";
import { ApiError, nextAccountEpoch, setAccountSession, subscribeClientSession } from "@/lib/api";
import { getMe, logout, steamLoginUrl } from "@/lib/account-api";
import { ActionableError } from "./actionable-error";
import { NotFoundMessage } from "./not-found-message";
import { buttonClass } from "@/components/ui/button";
export interface AccountScope {
  steamId: string | null;
  accountIncarnation: string | null;
  epoch: number;
  checking: boolean;
}
const KNOWN_ROUTES = ["/", "/decision-report", "/dna", "/recommend"];
const initial: AccountScope = { steamId: null, accountIncarnation: null, epoch: 0, checking: true };
const Context = createContext<AccountScope>(initial);
export function useAccountScope(): AccountScope {
  return useContext(Context);
}
export function AccountShell({ children }: { children: React.ReactNode }) {
  const [scope, setScope] = useState<AccountScope>(initial);
  const pathname = usePathname();
  const current = useRef(scope);
  const [error, setError] = useState<string | null>(null);
  const [authFailed, setAuthFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const retry = useRef<() => void>(() => {});
  useEffect(() => {
    let alive = true;
    let sequence = 0;
    let controller: AbortController | undefined;
    function publish(next: AccountScope) {
      current.current = next;
      setAccountSession(next);
      setScope(next);
    }
    async function bootstrap() {
      const own = ++sequence;
      controller?.abort();
      controller = new AbortController();
      publish({ ...current.current, checking: true });
      setError(null);
      try {
        const identity = await getMe(controller.signal);
        if (!alive || own !== sequence) return;
        const old = current.current;
        const changed =
          identity.steam_id !== old.steamId ||
          identity.account_incarnation !== old.accountIncarnation;
        if (changed) setBusy(false);
        publish({
          steamId: identity.steam_id,
          accountIncarnation: identity.account_incarnation,
          epoch: changed ? nextAccountEpoch() : old.epoch,
          checking: false,
        });
      } catch (failure) {
        if (!alive || own !== sequence) return;
        if (failure instanceof ApiError && failure.status === 401) {
          const old = current.current;
          publish({
            steamId: null,
            accountIncarnation: null,
            epoch: old.accountIncarnation ? nextAccountEpoch() : old.epoch,
            checking: false,
          });
        } else {
          setError(
            "We could not check your Steam connection. Check your connection and try again.",
          );
        }
      }
    }
    const unsubscribe = subscribeClientSession((reason) => {
      ++sequence;
      controller?.abort();
      publish({
        steamId: null,
        accountIncarnation: null,
        epoch: nextAccountEpoch(),
        checking: false,
      });
      setBusy(false);
      if (reason === "changed") void bootstrap();
    });
    const revalidate = () => {
      if (document.visibilityState !== "hidden") void bootstrap();
    };
    retry.current = () => {
      void bootstrap();
    };
    setAuthFailed(new URLSearchParams(window.location.search).get("error") === "auth_failed");
    void bootstrap();
    window.addEventListener("focus", revalidate);
    window.addEventListener("pageshow", revalidate);
    document.addEventListener("visibilitychange", revalidate);
    return () => {
      alive = false;
      ++sequence;
      controller?.abort();
      unsubscribe();
      window.removeEventListener("focus", revalidate);
      window.removeEventListener("pageshow", revalidate);
      document.removeEventListener("visibilitychange", revalidate);
    };
  }, []);
  async function signOut() {
    if (busy || scope.checking || !scope.accountIncarnation) return;
    const originating = { accountIncarnation: scope.accountIncarnation, epoch: scope.epoch };
    setBusy(true);
    setError(null);
    try {
      await logout(originating);
    } catch {
      if (
        current.current.accountIncarnation === originating.accountIncarnation &&
        current.current.epoch === originating.epoch
      )
        setError("We could not sign out. Please try again.");
    } finally {
      if (current.current.epoch === originating.epoch) setBusy(false);
    }
  }
  // Play next is the product's main destination, so it always carries the accent: a
  // quiet coral outline that fills in when it is the current page.
  const navClass = (href: string) => {
    const current = pathname === href;
    const tone =
      href === "/decision-report"
        ? current
          ? "bg-indigo-500/20 font-medium text-indigo-50 ring-1 ring-indigo-400/60"
          : "text-indigo-200 ring-1 ring-indigo-400/35 hover:bg-indigo-500/15 hover:text-indigo-50"
        : current
          ? "bg-slate-800 text-slate-50"
          : "text-slate-300 hover:bg-slate-900 hover:text-slate-50";
    return `inline-flex items-center gap-2 whitespace-nowrap rounded-full px-3 py-2 text-sm transition-colors duration-200 sm:px-3.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300 focus-visible:ring-offset-2 focus-visible:ring-offset-background ${tone}`;
  };
  // Signed out, the known private routes show the landing and any other URL shows
  // the not-found message. Page children never render without an account.
  const gated = pathname === null || KNOWN_ROUTES.includes(pathname);
  const showLanding = !scope.checking && !scope.accountIncarnation && gated;
  return (
    <Context.Provider value={scope}>
      <header className="border-b border-slate-800/70 bg-background">
        <div className="mx-auto flex max-w-4xl items-center justify-between gap-4 px-4 py-3">
          <Link
            href="/"
            className="inline-flex items-center gap-2.5 rounded-lg font-semibold tracking-tight text-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300 focus-visible:ring-offset-2 focus-visible:ring-offset-background"
          >
            <BrandMark />
            <span className="max-[400px]:sr-only">Hyperion</span>
          </Link>
          <nav aria-label="Main navigation" className="flex items-center gap-0.5 sm:gap-1">
            {scope.accountIncarnation && (
              <>
                <Link
                  href="/decision-report"
                  aria-current={pathname === "/decision-report" ? "page" : undefined}
                  className={navClass("/decision-report")}
                >
                  <Gamepad2 aria-hidden className="h-4 w-4" />
                  Play next
                </Link>
                <Link
                  href="/dna"
                  aria-current={pathname === "/dna" ? "page" : undefined}
                  className={navClass("/dna")}
                >
                  <UserRound aria-hidden className="h-4 w-4" />
                  Profile
                </Link>
              </>
            )}
            {scope.accountIncarnation && (
              <button
                type="button"
                disabled={scope.checking || busy}
                onClick={() => void signOut()}
                title="Sign out"
                className="ml-1 inline-flex h-9 w-9 items-center justify-center rounded-full text-slate-500 transition-colors duration-200 hover:bg-slate-900 hover:text-slate-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300 focus-visible:ring-offset-2 focus-visible:ring-offset-background disabled:opacity-50"
              >
                <LogOut aria-hidden className="h-4 w-4" />
                <span className="sr-only">{busy ? "Signing out…" : "Sign out"}</span>
              </button>
            )}
          </nav>
        </div>
      </header>
      <div className="mx-auto max-w-4xl space-y-3 px-4 pt-3">
        <p
          role="status"
          aria-live="polite"
          data-testid="account-status"
          data-steam-id={!scope.checking && scope.steamId ? scope.steamId : undefined}
          className="text-xs text-slate-400"
        >
          {scope.checking ? (
            "Checking Steam connection…"
          ) : scope.steamId ? (
            <span className="inline-flex items-center gap-1.5">
              <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-emerald-400/80" />
              Steam connected
            </span>
          ) : (
            <span className="sr-only">Not connected to Steam.</span>
          )}
        </p>
        {error && (
          <ActionableError
            message={error}
            onRetry={error.includes("sign out") ? () => void signOut() : () => retry.current()}
            retryLabel={error.includes("sign out") ? "Try sign out again" : "Try again"}
          />
        )}
        {showLanding && <Landing authFailed={authFailed} />}
      </div>
      {!scope.checking && !scope.accountIncarnation && !gated && <NotFoundMessage />}
      {scope.accountIncarnation && (
        <div
          key={`${scope.accountIncarnation}:${scope.epoch}`}
          hidden={scope.checking}
          inert={scope.checking}
        >
          {children}
        </div>
      )}
    </Context.Provider>
  );
}

function BrandMark() {
  // A rising arc over a horizon line: "what's next".
  return (
    <svg aria-hidden viewBox="0 0 24 24" className="h-6 w-6">
      <rect width="24" height="24" rx="7" className="fill-indigo-600" />
      <path
        d="M6 15.5a6 6 0 0 1 12 0"
        fill="none"
        strokeWidth="2.2"
        strokeLinecap="round"
        className="stroke-slate-50"
      />
      <path d="M5 18h14" strokeWidth="2.2" strokeLinecap="round" className="stroke-slate-50/60" />
    </svg>
  );
}

const POINTS = [
  {
    title: "Your real history.",
    body: "Hyperion reads your library, playtime and achievements.",
  },
  {
    title: "Reasons you can check.",
    body: "Every pick names the games of yours it is based on.",
  },
  {
    title: "Yours to remove.",
    body: "Export or delete everything from your profile at any time.",
  },
];

function Landing({ authFailed }: { authFailed: boolean }) {
  return (
    <section className="space-y-8 pb-24 pt-10 sm:pt-16">
      <div className="space-y-4">
        <h1 className="max-w-[18ch] text-4xl font-semibold tracking-tight text-slate-50 sm:text-5xl">
          What should you play tonight?
        </h1>
        <p className="max-w-[52ch] text-lg leading-relaxed text-slate-400">
          One pick from everything you&apos;ve played on Steam, PlayStation, Xbox and GOG.
        </p>
      </div>
      <ul className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        {POINTS.map((point) => (
          <li key={point.title} className="space-y-1">
            <p className="text-sm font-medium text-slate-50">{point.title}</p>
            <p className="text-sm leading-relaxed text-slate-400">{point.body}</p>
          </li>
        ))}
      </ul>
      <div className="space-y-3">
        {authFailed && (
          <p className="rounded-lg border border-rose-400/40 bg-rose-950/30 px-4 py-3 text-sm text-rose-200">
            We could not connect your Steam account. Please try connecting again.
          </p>
        )}
        <a href={steamLoginUrl()} className={buttonClass({ variant: "primary", size: "lg" })}>
          Connect Steam
        </a>
        <p className="text-sm text-slate-400">
          You sign in on Steam&apos;s own site. Hyperion never sees your password.
        </p>
      </div>
    </section>
  );
}
