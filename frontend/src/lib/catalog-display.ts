// Public catalog metadata is optional only for reports created before platform support.
export interface StoreLink {
  provider: "steam" | "playstation";
  url: string;
}
export interface CatalogPresentation {
  app_id: number;
  catalog_id?: string | null;
  platforms?: string[];
  store_links?: StoreLink[];
  cover_url?: string | null;
  steam_app_id?: number | null;
}
export function validCatalogKey(value: unknown): value is number {
  return typeof value === "number" && Number.isSafeInteger(value) && value !== 0;
}
function publicHttps(value: unknown): URL | null {
  if (typeof value !== "string") return null;
  try {
    const url = new URL(value);
    return url.protocol === "https:" && !url.username && !url.password && !url.port ? url : null;
  } catch {
    return null;
  }
}
function steamId(item: CatalogPresentation): number | null {
  // A native internal key can never identify a Steam asset, even in malformed metadata.
  if (!validCatalogKey(item.app_id) || item.app_id < 0) return null;
  const id = item.steam_app_id ?? (item.catalog_id == null ? item.app_id : null);
  return validCatalogKey(id) && id > 0 ? id : null;
}
export function catalogLinks(
  item: CatalogPresentation,
  platform: "all" | "playstation" | "pc" = "all",
): StoreLink[] {
  if (!validCatalogKey(item.app_id)) return [];
  const id = steamId(item);
  const legacy = item.catalog_id == null && !item.store_links?.length;
  const offers =
    legacy && id
      ? [{ provider: "steam" as const, url: `https://store.steampowered.com/app/${id}` }]
      : (item.store_links ?? []);
  const seen = new Set<string>();
  return offers
    .filter((offer) => {
      const url = publicHttps(offer.url);
      if (!url) return false;
      const valid =
        offer.provider === "steam"
          ? id !== null &&
            url.hostname === "store.steampowered.com" &&
            new RegExp(`^/app/${id}(?:/|$)`).test(url.pathname)
          : offer.provider === "playstation" &&
            ["playstation.com", "www.playstation.com", "store.playstation.com"].includes(
              url.hostname,
            );
      if (!valid || seen.has(offer.provider)) return false;
      seen.add(offer.provider);
      return true;
    })
    .sort((a, b) => {
      const preferred = platform === "pc" ? "steam" : "playstation";
      return Number(b.provider === preferred) - Number(a.provider === preferred);
    });
}
export function catalogPlatforms(item: CatalogPresentation): string[] {
  return [
    ...new Set(
      item.platforms?.length
        ? item.platforms
        : item.catalog_id == null && steamId(item)
          ? ["PC"]
          : [],
    ),
  ];
}
export function catalogArtwork(item: CatalogPresentation): {
  cover: string | null;
  portrait: string | null;
} {
  const id = steamId(item);
  const supplied = publicHttps(item.cover_url);
  const steamAsset =
    supplied && /(^|\.)(steamstatic\.com|steamcdn-a\.akamaihd\.net)$/.test(supplied.hostname);
  const root = id
    ? `https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/${id}`
    : null;
  // Steam's portrait capsule exists for most apps even when the catalog supplies its own
  // landscape cover; the card falls back to the cover when it does not.
  const portrait = root ? `${root}/library_600x900.jpg` : null;
  if (supplied && (id !== null || !steamAsset)) return { cover: supplied.href, portrait };
  if (!root) return { cover: null, portrait: null };
  return { cover: `${root}/header.jpg`, portrait };
}
export const storeLabel = (provider: StoreLink["provider"]): string =>
  provider === "playstation" ? "View on PlayStation" : "Check on Steam";
