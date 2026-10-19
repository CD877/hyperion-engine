import type { CatalogIdentity, ProviderReference } from "@/lib/decision-api";

// Identity facts are shown as text only. No store link is derived from an ID, and
// Hyperion's internal PlayStation alias is labelled as Hyperion's, not Sony's.
const REFERENCE_LABELS: Record<string, string> = {
  "steam:app_id": "Steam app",
  "playstation:hyperion_catalog_alias": "Hyperion PlayStation catalog alias",
  "playstation:product_id": "PlayStation Store product",
};
const label = (reference: ProviderReference) =>
  REFERENCE_LABELS[`${reference.provider}:${reference.namespace}`] ?? reference.namespace;

export function CatalogIdentityDetails({ identity }: { identity: CatalogIdentity }) {
  return (
    <div data-testid="catalog-identity" className="mt-2 space-y-1 text-xs">
      <p>
        Hyperion game <code className="break-all">{identity.hyperion_game_id}</code>
      </p>
      <ul className="space-y-1">
        {identity.releases.map((release) => (
          <li key={release.hyperion_release_id}>
            {release.name} · {release.platforms.join(", ")} ·{" "}
            <code className="break-all">{release.hyperion_release_id}</code>
            {release.provider_references.map((reference) => (
              <span
                key={`${reference.provider}:${reference.namespace}:${reference.external_id}`}
                className="block text-slate-500"
              >
                {label(reference)} {reference.external_id}
              </span>
            ))}
          </li>
        ))}
      </ul>
    </div>
  );
}
