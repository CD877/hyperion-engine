"use client";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { useAccountScope } from "@/components/account-shell";
import { ActionableError } from "@/components/actionable-error";
import { GamerDNACard } from "@/components/dna-card";
import { FavouritesSection } from "@/components/favourites-section";
import { PreferenceEditor } from "@/components/preference-editor";
import { PrivacyControls } from "@/components/privacy-controls";
import {
  CONNECTED_HISTORY_CHANGED,
  CONNECTOR_COMPLETED,
  type ConnectorCompletion,
} from "@/lib/connected-history";
import { assertAccountScope } from "@/lib/api";
import { fetchEvidenceProfile, type EvidenceProfile } from "@/lib/profile-api";
import { fetchPreferences, type Preferences } from "@/lib/preferences-api";
const platformNames: Record<ConnectorCompletion["platform"], string> = {
  steam: "Steam",
  playstation: "PlayStation",
  xbox: "Xbox",
  gog: "GOG",
};
// `children` renders between preferences and the privacy controls, so the page
// can order sections without moving any of the fenced reads in this component.
export function DnaClient({ children }: { children?: ReactNode } = {}) {
  const account = useAccountScope();
  const [profile, setProfile] = useState<EvidenceProfile | null>(null);
  const [preferences, setPreferences] = useState<Preferences | null>(null);
  const [profileError, setProfileError] = useState(false);
  const [preferencesError, setPreferencesError] = useState(false);
  const [profileLoading, setProfileLoading] = useState(true);
  const [retry, setRetry] = useState(0);
  const [profileRefresh, setProfileRefresh] = useState(0);
  // True while the latest refresh is an additive one that keeps the profile on screen.
  const [quiet, setQuiet] = useState(false);
  const preferenceRead = useRef(0);
  const profileRead = useRef(0);
  const [completed, setCompleted] = useState<ConnectorCompletion[]>([]);
  useEffect(() => {
    function refresh(event: Event) {
      const detail = (event as CustomEvent).detail;
      if (
        account.checking ||
        !detail ||
        detail.accountIncarnation !== account.accountIncarnation ||
        detail.epoch !== account.epoch
      )
        return;
      try {
        assertAccountScope(detail);
        ++profileRead.current;
        // An additive refresh keeps the current profile on screen; a removal clears it.
        const additive = detail.quiet === true;
        setQuiet(additive);
        if (!additive) setProfile(null);
        setProfileRefresh((n) => n + 1);
      } catch {
        /* Discard a response from an obsolete account. */
      }
    }
    function acknowledge(event: Event) {
      const detail = (event as CustomEvent<ConnectorCompletion>).detail;
      if (
        account.checking ||
        !detail ||
        detail.accountIncarnation !== account.accountIncarnation ||
        detail.epoch !== account.epoch
      )
        return;
      setCompleted((list) => [...list.filter((c) => c.platform !== detail.platform), detail]);
    }
    setCompleted([]);
    setQuiet(false); // Never keep another account's profile visible while this one loads.
    window.addEventListener(CONNECTED_HISTORY_CHANGED, refresh);
    window.addEventListener(CONNECTOR_COMPLETED, acknowledge);
    return () => {
      window.removeEventListener(CONNECTED_HISTORY_CHANGED, refresh);
      window.removeEventListener(CONNECTOR_COMPLETED, acknowledge);
    };
  }, [account.accountIncarnation, account.epoch, account.checking]);
  useEffect(() => {
    if (!account.accountIncarnation || account.checking) return;
    const scope = { accountIncarnation: account.accountIncarnation, epoch: account.epoch };
    const controller = new AbortController();
    let alive = true;
    const ownRead = ++profileRead.current;
    setProfileLoading(true);
    setProfileError(false);
    void fetchEvidenceProfile(scope, controller.signal)
      .then((next) => {
        assertAccountScope(scope);
        if (alive && ownRead === profileRead.current) setProfile(next);
      })
      .catch(() => {
        try {
          assertAccountScope(scope);
          if (alive && ownRead === profileRead.current) setProfileError(true);
        } catch {
          /* Obsolete view. */
        }
      })
      .finally(() => {
        try {
          assertAccountScope(scope);
          if (alive && ownRead === profileRead.current) setProfileLoading(false);
        } catch {
          /* Obsolete view. */
        }
      });
    return () => {
      alive = false;
      controller.abort();
    };
  }, [account.accountIncarnation, account.epoch, account.checking, retry, profileRefresh]);
  useEffect(() => {
    if (!account.accountIncarnation || account.checking) return;
    const scope = { accountIncarnation: account.accountIncarnation, epoch: account.epoch };
    const controller = new AbortController();
    let alive = true;
    const ownRead = ++preferenceRead.current;
    setPreferencesError(false);
    void fetchPreferences(scope, controller.signal)
      .then((next) => {
        assertAccountScope(scope);
        if (alive && ownRead === preferenceRead.current) setPreferences(next);
      })
      .catch(() => {
        try {
          assertAccountScope(scope);
          if (alive && ownRead === preferenceRead.current) setPreferencesError(true);
        } catch {
          /* Obsolete view. */
        }
      });
    return () => {
      alive = false;
      controller.abort();
    };
  }, [account.accountIncarnation, account.epoch, account.checking, retry]);
  if (!account.accountIncarnation) return null;
  return (
    <div className="w-full space-y-12">
      <header className="space-y-2">
        <h1 className="text-3xl font-semibold tracking-tight text-slate-50 sm:text-4xl">
          Your gaming profile
        </h1>
        <p className="max-w-[60ch] text-slate-400">What you play, and the accounts behind it.</p>
        {completed.map((c) => (
          <p key={c.platform} className="text-sm text-emerald-200/90">
            {platformNames[c.platform]} connected · {c.games.toLocaleString("en-GB")}{" "}
            {c.games === 1 ? "game" : "games"} added
          </p>
        ))}
      </header>
      {profileLoading && !(quiet && profile) && (
        <p role="status" className="text-slate-400">
          Loading your gaming profile…
        </p>
      )}
      {profileLoading && quiet && profile && (
        <p role="status" className="text-sm text-slate-500">
          Updating your profile…
        </p>
      )}
      {profileError && !(quiet && profile) && (
        <ActionableError
          message="We could not load your profile. Check your connection and try again. You can still review preferences below."
          onRetry={() => setRetry((n) => n + 1)}
        />
      )}
      {profile && profileError && (
        <p className="text-sm text-amber-200">
          Showing the last profile we loaded. Recent changes may not appear yet.
        </p>
      )}
      {profile && (!profileLoading || quiet) && (
        <GamerDNACard profile={profile} timezone={preferences?.timezone ?? null} />
      )}
      {preferencesError && (
        <ActionableError
          message="We could not load your preferences. Try again before editing so you work from your latest saved version."
          onRetry={() => setRetry((n) => n + 1)}
        />
      )}
      <details className="group rounded-2xl border border-slate-800/80">
        <summary className="cursor-pointer rounded-2xl px-5 py-4 text-xl font-semibold text-slate-50 transition-colors duration-200 hover:bg-slate-900/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300 focus-visible:ring-offset-2 focus-visible:ring-offset-background">
          Your preferences
        </summary>
        {preferences ? (
          <PreferenceEditor
            initial={preferences}
            onPersisted={(next) => {
              ++preferenceRead.current;
              setPreferences(next);
              setPreferencesError(false);
              setProfileRefresh((n) => n + 1);
            }}
          />
        ) : (
          !preferencesError && (
            <p
              role="status"
              className="border-t border-slate-800/80 px-5 py-5 text-slate-400 sm:px-6"
            >
              Loading your preferences…
            </p>
          )
        )}
      </details>
      <FavouritesSection
        scope={{ accountIncarnation: account.accountIncarnation, epoch: account.epoch }}
      />
      {children}
      <PrivacyControls />
    </div>
  );
}
