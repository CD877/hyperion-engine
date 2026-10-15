"use client";
import Link from "next/link";
import { createContext, useContext, useEffect, useRef, useState } from "react";
import { ApiError, nextAccountEpoch, setAccountSession, subscribeClientSession } from "@/lib/api";
import { getMe, logout, steamLoginUrl } from "@/lib/account-api";
import { ActionableError } from "./actionable-error";
export interface AccountScope {
  steamId: string | null;
  accountIncarnation: string | null;
  epoch: number;
  checking: boolean;
}
const initial: AccountScope = { steamId: null, accountIncarnation: null, epoch: 0, checking: true };
const Context = createContext<AccountScope>(initial);
export function useAccountScope(): AccountScope {
  return useContext(Context);
}
export function AccountShell({ children }: { children: React.ReactNode }) {
  const [scope, setScope] = useState<AccountScope>(initial);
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
  return (
    <Context.Provider value={scope}>
      <header className="container flex flex-wrap items-center justify-between gap-4 py-4">
        <Link href="/" className="font-semibold">
          Hyperion
        </Link>
        <nav aria-label="Main navigation" className="flex flex-wrap items-center gap-4 text-sm">
          <Link href="/decision-report">Help me choose</Link>
          <Link href="/dna">My profile</Link>
          {scope.accountIncarnation && (
            <button type="button" disabled={scope.checking || busy} onClick={() => void signOut()}>
              {busy ? "Signing out…" : "Sign out"}
            </button>
          )}
        </nav>
      </header>
      <div className="container space-y-4 py-4">
        <p role="status" aria-live="polite">
          {scope.checking
            ? "Checking Steam connection…"
            : scope.steamId
              ? `Steam connected · ${scope.steamId}`
              : "Connect Steam to get started."}
        </p>
        {authFailed && !scope.accountIncarnation && (
          <p>We could not connect your Steam account. Please try connecting again.</p>
        )}
        {error && (
          <ActionableError
            message={error}
            onRetry={error.includes("sign out") ? () => void signOut() : () => retry.current()}
            retryLabel={error.includes("sign out") ? "Try sign out again" : "Try again"}
          />
        )}
        {!scope.checking && !scope.accountIncarnation && (
          <a
            href={steamLoginUrl()}
            className="inline-block rounded-full bg-indigo-600 px-6 py-2.5 text-sm font-semibold text-white"
          >
            Connect Steam
          </a>
        )}
      </div>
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
