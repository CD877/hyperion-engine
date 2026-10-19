"use client";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { useAccountScope } from "@/components/account-shell";
import { ActionableError } from "@/components/actionable-error";
import { GamerDNACard } from "@/components/dna-card";
import { PreferenceEditor } from "@/components/preference-editor";
import { PrivacyControls } from "@/components/privacy-controls";
import { assertAccountScope } from "@/lib/api";
import { fetchEvidenceProfile, type EvidenceProfile } from "@/lib/profile-api";
import { fetchPreferences, type Preferences } from "@/lib/preferences-api";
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
  const preferenceRead = useRef(0);
  useEffect(() => {
    if (!account.accountIncarnation || account.checking) return;
    const scope = { accountIncarnation: account.accountIncarnation, epoch: account.epoch };
    const controller = new AbortController();
    let alive = true;
    setProfileLoading(true);
    setProfileError(false);
    void fetchEvidenceProfile(scope, controller.signal)
      .then((next) => {
        assertAccountScope(scope);
        if (alive) setProfile(next);
      })
      .catch(() => {
        try {
          assertAccountScope(scope);
          if (alive) setProfileError(true);
        } catch {
          /* Obsolete view. */
        }
      })
      .finally(() => {
        try {
          assertAccountScope(scope);
          if (alive) setProfileLoading(false);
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
    <div className="w-full space-y-8">
      <header className="space-y-2">
        <h1 className="text-3xl font-semibold tracking-tight text-slate-100">
          Your evidence profile
        </h1>
        <p className="max-w-[70ch] text-slate-400">
          What Hyperion has learned from your connected gaming history and what you&rsquo;ve told
          it.
        </p>
      </header>
      {profileLoading && (
        <p role="status" className="text-slate-400">
          Loading your evidence profile…
        </p>
      )}
      {profileError && (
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
      {profile && !profileLoading && (
        <GamerDNACard profile={profile} timezone={preferences?.timezone ?? null} />
      )}
      {preferencesError && (
        <ActionableError
          message="We could not load your preferences. Try again before editing so you work from your latest saved version."
          onRetry={() => setRetry((n) => n + 1)}
        />
      )}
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
          <p role="status" className="text-slate-400">
            Loading your preferences…
          </p>
        )
      )}
      {children}
      <PrivacyControls />
    </div>
  );
}
