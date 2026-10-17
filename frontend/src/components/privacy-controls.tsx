"use client";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { ApiError, assertAccountScope } from "@/lib/api";
import { deleteMyData, exportMyData } from "@/lib/privacy-api";
import { useAccountScope } from "./account-shell";
import { ActionableError } from "./actionable-error";
const EXPORT_FILENAME = "hyperion-owner-export.json";
const focusRing =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 focus-visible:ring-offset-2 focus-visible:ring-offset-slate-950";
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
      setStatus("Export download started. Keep the file somewhere private.");
    } catch (failure) {
      if (alive.current && !own.signal.aborted) {
        releaseDownload();
        setError(
          failure instanceof ApiError && failure.code === "export_busy"
            ? "Another private export is running. Please wait a moment and try Download my data again."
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
          "Deletion could not be confirmed. The request may already have revoked this Hyperion account. Check your connection and try the deletion again. If you are asked to sign in, the old session has ended. Contact whoever runs this Hyperion instance if you need help checking.",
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
      className="space-y-4 rounded-2xl border border-slate-800 p-5 sm:p-6"
    >
      <div className="space-y-1">
        <h2 id="privacy-title" className="text-lg font-semibold text-slate-200">
          Your data
        </h2>
        <p className="max-w-[70ch] text-sm text-slate-400">
          Download a copy of what Hyperion stores about you (history, preferences, saved suggestions
          and feedback) as a JSON file. It contains personal data, so keep it private.
        </p>
      </div>
      {error && <ActionableError message={error} />}
      {status && (
        <p role="status" className="text-sm text-slate-200">
          {status}
        </p>
      )}
      {busy === "delete" && (
        <p role="status" className="text-sm text-slate-200">
          Deleting your Hyperion data. Waiting for confirmation…
        </p>
      )}
      <fieldset disabled={account.checking || busy !== null} className="space-y-4">
        <legend className="sr-only">Privacy actions</legend>
        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            onClick={() => void download()}
            className={`rounded-md border border-slate-700 px-4 py-2 text-sm text-slate-200 hover:bg-slate-800 disabled:opacity-50 ${focusRing}`}
          >
            {busy === "export" ? "Preparing private download…" : "Download my data"}
          </button>
          {!confirming && (
            <button
              ref={deletionOpener}
              type="button"
              onClick={() => {
                setConfirming(true);
                setConfirmed(false);
                setError(null);
                setStatus(null);
              }}
              className={`rounded-md border border-rose-500/50 px-4 py-2 text-sm text-rose-200 hover:bg-rose-950/40 disabled:opacity-50 ${focusRing}`}
            >
              Delete my Hyperion data
            </button>
          )}
        </div>
        {confirming && (
          <section
            aria-labelledby="delete-confirm-title"
            className="space-y-3 rounded-xl border border-rose-500/40 bg-rose-950/20 p-4"
          >
            <h3 id="delete-confirm-title" className="font-semibold text-rose-200">
              Confirm Hyperion data deletion
            </h3>
            <p className="max-w-[70ch] text-sm text-slate-200">
              This removes your active Hyperion account data: imported history, profile,
              preferences, game corrections, saved recommendations and feedback. It also signs you
              out of Hyperion.
            </p>
            <p className="max-w-[70ch] text-sm text-slate-200">
              Your Steam account and games are not deleted. Shared game catalog data is kept.
            </p>
            <p className="max-w-[70ch] text-sm text-slate-400">
              Existing offline backups are not immediately erased. They may keep copies until the
              operator&rsquo;s backup retention period ends. A minimal deletion record is kept for
              at least as long as backups can be restored, so a restore cannot bring erased data
              back.
            </p>
            <label className="flex items-start gap-2 text-sm text-slate-200">
              <input
                ref={confirmationInput}
                type="checkbox"
                className={`mt-0.5 ${focusRing}`}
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
                className={`rounded-md bg-rose-700 px-4 py-2 text-sm font-semibold text-white hover:bg-rose-600 disabled:opacity-50 ${focusRing}`}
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
                className={`rounded-md border border-slate-700 px-4 py-2 text-sm text-slate-200 hover:bg-slate-800 ${focusRing}`}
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
