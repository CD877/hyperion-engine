"use client";
import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { ApiError, assertAccountScope, type AccountRequestScope } from "@/lib/api";
import {
  declareFavourite,
  removeFavourite,
  searchCatalog,
  skipShelf,
  unskipShelf,
  type SearchHit,
  type ShelfAnswer,
  type ShelfKey,
  type Shelves,
} from "@/lib/favourites-api";
import {
  ASK_AGAIN_LABEL,
  CANCEL_SEARCH_LABEL,
  CHANGE_LABEL,
  HIDE_SKIPPED_LABEL,
  NOT_FOR_ME_ERROR,
  NO_RESULTS_LINE,
  PROMPTS,
  REMOVE_LABEL,
  SEARCH_ERROR,
  SEARCH_HINT,
  SEARCH_LABEL,
  SHELVES_HEADING,
  SHOW_SKIPPED_LABEL,
  SKIP_LABEL,
  WRITE_ERROR,
  askAgainName,
  basisLines,
  changeAnswerName,
  chooseName,
  consequenceText,
  removeAnswerName,
  savedText,
  shelfAnswerLine,
  shelfRemovedText,
  shelfSearchName,
} from "@/lib/favourites";

const button =
  "rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 disabled:opacity-50";
const MIN_QUERY = 2;

// A search for one shelf. It belongs to that shelf: a result can only answer the shelf that
// searched, and its list of results is cleared when the account changes.
function ShelfSearch({
  shelf,
  scope,
  busy,
  onChoose,
  onCancel,
}: {
  shelf: ShelfKey;
  scope: AccountRequestScope;
  busy: boolean;
  onChoose: (hit: SearchHit) => void;
  onCancel?: () => void;
}) {
  const { accountIncarnation, epoch } = scope;
  const hintId = useId();
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<readonly SearchHit[] | null>(null);
  const [searchFailed, setSearchFailed] = useState(false);
  const alive = useRef(true);
  const lastSearch = useRef(0);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  // Another account must never inherit this account's search.
  useEffect(() => {
    setQuery("");
    setHits(null);
    setSearchFailed(false);
    lastSearch.current += 1;
  }, [accountIncarnation, epoch]);

  const trimmed = query.trim();
  const showHint = trimmed.length > 0 && trimmed.length < MIN_QUERY;

  async function search(event: FormEvent) {
    event.preventDefault();
    if (trimmed.length < MIN_QUERY) return;
    const originating = Object.freeze({ accountIncarnation, epoch });
    const ticket = ++lastSearch.current;
    setSearchFailed(false);
    try {
      const found = await searchCatalog(trimmed, originating);
      assertAccountScope(originating);
      if (!alive.current || ticket !== lastSearch.current) return;
      setHits(found);
    } catch {
      try {
        assertAccountScope(originating);
        if (!alive.current || ticket !== lastSearch.current) return;
        setHits(null);
        setSearchFailed(true);
      } catch {}
    }
  }

  return (
    <div className="space-y-2">
      <form onSubmit={(event) => void search(event)} className="flex flex-wrap gap-2">
        <input
          type="search"
          value={query}
          maxLength={100}
          aria-label={shelfSearchName(PROMPTS[shelf])}
          aria-describedby={showHint ? hintId : undefined}
          onChange={(event) => setQuery(event.target.value)}
          className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400"
        />
        <button type="submit" className={button} disabled={busy || trimmed.length < MIN_QUERY}>
          {SEARCH_LABEL}
        </button>
        {onCancel && (
          <button type="button" className={button} disabled={busy} onClick={onCancel}>
            {CANCEL_SEARCH_LABEL}
          </button>
        )}
      </form>
      {showHint && (
        <p id={hintId} className="text-xs text-slate-400">
          {SEARCH_HINT}
        </p>
      )}
      {searchFailed && (
        <p role="alert" className="text-sm text-amber-200">
          {SEARCH_ERROR}
        </p>
      )}
      {hits !== null && hits.length === 0 && (
        <p className="text-sm text-slate-300">{NO_RESULTS_LINE}</p>
      )}
      {hits !== null && hits.length > 0 && (
        <ul className="space-y-2">
          {hits.map((hit) => (
            <li key={hit.app_id}>
              <button
                type="button"
                className={button}
                disabled={busy}
                aria-label={chooseName(hit.name)}
                onClick={() => onChoose(hit)}
              >
                {hit.name}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

// One prompt, named for assistive technology by its own words.
function ShelfGroup({ shelf, children }: { shelf: ShelfKey; children: ReactNode }) {
  const id = useId();
  return (
    <div role="group" aria-labelledby={id} className="space-y-3 rounded-lg bg-slate-900/60 p-3">
      <h4 id={id} className="text-sm font-medium text-slate-100">
        {PROMPTS[shelf]}
      </h4>
      {children}
    </div>
  );
}

// The hall of fame: a few open prompts at a time, each answered with one game or skipped.
// Every answer is a plain write that says what it changed. Nothing here calls a
// recommendation endpoint, and nothing says how many prompts are left: the section reads the
// shelves again through `onWritten`.
export function FavouritesShelves({
  scope,
  shelves,
  onWritten,
}: {
  scope: AccountRequestScope;
  shelves: Shelves;
  onWritten: () => void;
}) {
  const { accountIncarnation, epoch } = scope;
  const skippedId = useId();
  const [note, setNote] = useState<string | null>(null);
  const [changing, setChanging] = useState<ShelfKey | null>(null);
  const [showSkipped, setShowSkipped] = useState(false);
  // Bumped after an answer is saved, so every search starts empty again.
  const [searches, setSearches] = useState(0);
  const [busy, setBusy] = useState(false);
  const locked = useRef(false);
  const alive = useRef(true);
  const onWrittenRef = useRef(onWritten);
  onWrittenRef.current = onWritten;
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  // Another account must never inherit this account's announcement.
  useEffect(() => {
    setNote(null);
    setChanging(null);
    setShowSkipped(false);
  }, [accountIncarnation, epoch]);

  // Runs one write under the scope it started in. The answer to a write made for another
  // account is ignored without a word.
  async function run(write: (originating: AccountRequestScope) => Promise<void>) {
    if (locked.current) return;
    const originating = Object.freeze({ accountIncarnation, epoch });
    locked.current = true;
    setBusy(true);
    setNote(null);
    try {
      await write(originating);
    } catch (e) {
      try {
        assertAccountScope(originating);
        if (!alive.current) return;
        const code = e instanceof ApiError ? e.code : undefined;
        if (code === "account_context_changed") return;
        setNote(code === "favourite_not_for_me" ? NOT_FOR_ME_ERROR : WRITE_ERROR);
      } catch {}
    } finally {
      locked.current = false;
      if (alive.current) setBusy(false);
    }
  }

  function declare(shelf: ShelfKey, target: { app_id: number; name: string }) {
    void run(async (originating) => {
      const result = await declareFavourite(shelf, target.app_id, originating);
      assertAccountScope(originating);
      if (!alive.current) return;
      setNote(
        result.consequence
          ? consequenceText(result.consequence, target.name)
          : savedText(target.name),
      );
      setChanging(null);
      setSearches((count) => count + 1);
      onWrittenRef.current();
    });
  }

  function remove(answer: ShelfAnswer) {
    void run(async (originating) => {
      const result = await removeFavourite(answer.prompt_key, answer.app_id, originating);
      assertAccountScope(originating);
      if (!alive.current) return;
      setNote(
        result.consequence
          ? consequenceText(result.consequence, answer.name)
          : shelfRemovedText(answer.name),
      );
      setChanging(null);
      onWrittenRef.current();
    });
  }

  // A skip and its undo announce nothing: the shelf simply leaves or joins the open ones.
  function setSkipped(shelf: ShelfKey, skipped: boolean) {
    void run(async (originating) => {
      await (skipped ? skipShelf(shelf, originating) : unskipShelf(shelf, originating));
      assertAccountScope(originating);
      if (!alive.current) return;
      onWrittenRef.current();
    });
  }

  const { answered, skipped, dose } = shelves;

  return (
    <div className="space-y-4">
      <h3 className="text-sm font-medium text-slate-100">{SHELVES_HEADING}</h3>
      {note && (
        <div
          role="status"
          className="flex flex-wrap items-center gap-3 rounded-lg bg-slate-800/60 px-3 py-2 text-sm text-slate-100"
        >
          <span>{note}</span>
        </div>
      )}
      {dose.map((open) => (
        <ShelfGroup key={open.prompt_key} shelf={open.prompt_key}>
          {open.suggestions.length > 0 && (
            <ul className="space-y-2">
              {open.suggestions.map((suggestion) => {
                const lines = basisLines(suggestion);
                return (
                  <li key={suggestion.app_id} className="space-y-1">
                    <button
                      type="button"
                      className={button}
                      disabled={busy}
                      onClick={() => declare(open.prompt_key, suggestion)}
                    >
                      {suggestion.name}
                    </button>
                    {lines.length > 0 && (
                      <ul className="text-xs text-slate-400">
                        {lines.map((line) => (
                          <li key={line}>{line}</li>
                        ))}
                      </ul>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
          <ShelfSearch
            key={searches}
            shelf={open.prompt_key}
            scope={scope}
            busy={busy}
            onChoose={(hit) => declare(open.prompt_key, hit)}
          />
          <button
            type="button"
            className={button}
            disabled={busy}
            onClick={() => setSkipped(open.prompt_key, true)}
          >
            {SKIP_LABEL}
          </button>
        </ShelfGroup>
      ))}
      {answered.length > 0 && (
        <ul className="space-y-2">
          {answered.map((answer) => {
            const prompt = PROMPTS[answer.prompt_key];
            return (
              <li key={answer.prompt_key} className="space-y-2">
                <div className="flex flex-wrap items-center gap-3">
                  <span className="text-sm text-slate-100">
                    {shelfAnswerLine(prompt, answer.name)}
                  </span>
                  <button
                    type="button"
                    className={button}
                    disabled={busy}
                    aria-label={changeAnswerName(prompt)}
                    onClick={() =>
                      setChanging(changing === answer.prompt_key ? null : answer.prompt_key)
                    }
                  >
                    {CHANGE_LABEL}
                  </button>
                  <button
                    type="button"
                    className={button}
                    disabled={busy}
                    aria-label={removeAnswerName(prompt)}
                    onClick={() => remove(answer)}
                  >
                    {REMOVE_LABEL}
                  </button>
                </div>
                {changing === answer.prompt_key && (
                  <ShelfSearch
                    key={searches}
                    shelf={answer.prompt_key}
                    scope={scope}
                    busy={busy}
                    onChoose={(hit) => declare(answer.prompt_key, hit)}
                    onCancel={() => setChanging(null)}
                  />
                )}
              </li>
            );
          })}
        </ul>
      )}
      {skipped.length > 0 && (
        <div className="space-y-3">
          <button
            type="button"
            className={button}
            disabled={busy}
            aria-expanded={showSkipped}
            aria-controls={skippedId}
            onClick={() => setShowSkipped(!showSkipped)}
          >
            {showSkipped ? HIDE_SKIPPED_LABEL : SHOW_SKIPPED_LABEL}
          </button>
          <div id={skippedId} className="space-y-3">
            {showSkipped &&
              skipped.map((shelf) => (
                <ShelfGroup key={shelf} shelf={shelf}>
                  <ShelfSearch
                    key={searches}
                    shelf={shelf}
                    scope={scope}
                    busy={busy}
                    onChoose={(hit) => declare(shelf, hit)}
                  />
                  <button
                    type="button"
                    className={button}
                    disabled={busy}
                    aria-label={askAgainName(PROMPTS[shelf])}
                    onClick={() => setSkipped(shelf, false)}
                  >
                    {ASK_AGAIN_LABEL}
                  </button>
                </ShelfGroup>
              ))}
          </div>
        </div>
      )}
    </div>
  );
}
