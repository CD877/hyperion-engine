"use client";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { ApiError, assertAccountScope } from "@/lib/api";
import { deleteMyData, exportMyData } from "@/lib/privacy-api";
import { useAccountScope } from "./account-shell";
import { ActionableError } from "./actionable-error";
const EXPORT_FILENAME = "hyperion-owner-export.json";
export function PrivacyControls() {
  const account = useAccountScope();
  const router = useRouter();
  const scope = useMemo(
    () =>
      account.accountIncarnation
        ? Object.freeze({ accountIncarnation: account.accountIncarnation, epoch: account.epoch })
        : null,
    [account.accountIncarnation, account.epoch],
  );
  const [busy, setBusy] = useState<"export" | "delete" | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const controller = useRef<AbortController | null>(null);
  const alive = useRef(true);
  const confirmationInput = useRef<HTMLInputElement>(null);
  const deletionOpener = useRef<HTMLButtonElement>(null);
  const restoreOpenerFocus = useRef(false);
  const objectUrl = useRef<string | null>(null);
  const revokeTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  function releaseDownload() {
    if (revokeTimer.current) clearTimeout(revokeTimer.current);
    revokeTimer.current = null;
    if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
    objectUrl.current = null;
  }
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      controller.current?.abort();
      releaseDownload();
    };
  }, [scope]);
  useEffect(() => {
    if (!alive.current || !scope || account.checking) return;
    try {
      assertAccountScope(scope);
    } catch {
      return;
    }
    if (confirming) confirmationInput.current?.focus();
    else if (restoreOpenerFocus.current) {
      restoreOpenerFocus.current = false;
      deletionOpener.current?.focus();
    }
  }, [confirming, account.checking, scope]);
  function canStart() {
    if (!scope || account.checking || controller.current) return false;
    try {
      assertAccountScope(scope);
      return true;
    } catch {
      return false;
    }
  }
  async function download() {
    if (!canStart() || !scope) return;
    const originating = scope;
    const own = new AbortController();
    controller.current = own;
    setBusy("export");
    setError(null);
    setStatus(null);
    try {
      const blob = await exportMyData(originating, own.signal);
      assertAccountScope(originating);
      if (!alive.current || own.signal.aborted) return;
      releaseDownload();
      const url = URL.createObjectURL(blob);
      objectUrl.current = url;
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = EXPORT_FILENAME;
      document.body.appendChild(anchor);
      try {
        anchor.click();
      } finally {
        anchor.remove();
      }
      revokeTimer.current = setTimeout(releaseDownload, 1000);
      setStatus("Export download started. Keep the downloaded JSON private.");
    } catch (failure) {
      if (alive.current && !own.signal.aborted) {
        releaseDownload();
        setError(
          failure instanceof ApiError && failure.code === "export_busy"
            ? "Another private export is running. Please wait and try Download my data again."
            : "We could not download your complete export. Check your connection and try Download my data again.",
        );
      }
    } finally {
      if (alive.current && controller.current === own) {
        controller.current = null;
        setBusy(null);
      }
    }
  }
  async function erase() {
    if (!confirmed || !canStart() || !scope) return;
    const originating = scope;
    const own = new AbortController();
    controller.current = own;
    setBusy("delete");
    setError(null);
    setStatus(null);
    try {
      await deleteMyData(originating, own.signal, () => {
        if (alive.current && !own.signal.aborted) router.replace("/");
      });
    } catch {
      if (alive.current && !own.signal.aborted)
        setError(
          "Deletion completion could not be confirmed. The request may already have revoked this Hyperion account. Check your connection and retry the confirmed deletion. If a sign-in prompt appears, the old session is no longer valid; contact the private instance operator if you need help checking completion.",
        );
    } finally {
      if (alive.current && controller.current === own) {
        controller.current = null;
        setBusy(null);
      }
    }
  }
  if (!scope) return null;
  return (
    <section
      aria-labelledby="privacy-title"
      className="space-y-4 rounded-2xl border border-slate-700 bg-slate-900/50 p-6"
    >
      <h2 id="privacy-title" className="text-xl font-semibold">
        Your private data
      </h2>
      <p className="text-sm text-slate-300">
        Download your Hyperion data as private JSON, including retained history, preferences, saved
        recommendations and feedback. The file can contain personal data; keep it somewhere private.
      </p>
      {error && <ActionableError message={error} />}
      {status && <p role="status">{status}</p>}
      {busy === "delete" && (
        <p role="status">Deleting your Hyperion data. Waiting for confirmation…</p>
      )}
      <fieldset disabled={account.checking || busy !== null} className="space-y-4">
        <legend className="sr-only">Privacy actions</legend>
        <button
          type="button"
          onClick={() => void download()}
          className="rounded-md border border-slate-600 px-4 py-2 text-sm"
        >
          {busy === "export" ? "Preparing private download…" : "Download my data"}
        </button>
        {!confirming ? (
          <button
            ref={deletionOpener}
            type="button"
            onClick={() => {
              setConfirming(true);
              setConfirmed(false);
              setError(null);
              setStatus(null);
            }}
            className="ml-3 rounded-md border border-rose-500/60 px-4 py-2 text-sm text-rose-200"
          >
            Delete my Hyperion data
          </button>
        ) : (
          <section
            aria-labelledby="delete-confirm-title"
            className="space-y-3 rounded-xl border border-rose-500/40 p-4"
          >
            <h3 id="delete-confirm-title" className="font-semibold">
              Confirm Hyperion data deletion
            </h3>
            <p className="text-sm">
              This removes your active Hyperion account data: imported history, profile,
              preferences, game corrections, saved recommendations and feedback. It signs you out of
              Hyperion.
            </p>
            <p className="text-sm">
              Your Steam account and games are not deleted. Shared game catalog data is kept.
            </p>
            <p className="text-sm">
              Existing offline backups are not immediately erased. They may retain copies until the
              operator&rsquo;s backup retention expires. A minimal deletion record is kept for at
              least the lifetime of restorable backups to prevent recovery from reactivating erased
              data.
            </p>
            <label className="flex items-start gap-2 text-sm">
              <input
                ref={confirmationInput}
                type="checkbox"
                checked={confirmed}
                onChange={(e) => setConfirmed(e.target.checked)}
              />
              <span>I understand this removes my active Hyperion data.</span>
            </label>
            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                disabled={!confirmed}
                onClick={() => void erase()}
                className="rounded-md bg-rose-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
              >
                Permanently delete my Hyperion data
              </button>
              <button
                type="button"
                onClick={() => {
                  if (!canStart()) return;
                  restoreOpenerFocus.current = true;
                  setConfirming(false);
                  setConfirmed(false);
                  setError(null);
                }}
                className="rounded-md border border-slate-600 px-4 py-2 text-sm"
              >
                Cancel deletion
              </button>
            </div>
          </section>
        )}
      </fieldset>
    </section>
  );
}
