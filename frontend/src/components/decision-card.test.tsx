import { expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import wire from "../../../docs/contracts/fixtures/private-api-v1.json";
import { runFixture } from "@/test-fixtures/private-api";
import type { CatalogIdentity, RunItem } from "@/lib/decision-api";
import { DecisionCard } from "./decision-card";
const item = () => runFixture().run.items[0] as RunItem;
it("labels PlayStation history without claiming Steam ownership or purchase need", () => {
  render(
    <DecisionCard
      item={{
        ...item(),
        explanation: { library_sources: ["playstation"], playstation_basis: "played_history" },
      }}
      runId="psn-run"
    />,
  );
  expect(screen.getByText("Played on PlayStation")).toBeVisible();
  expect(screen.queryByText("In your library")).not.toBeInTheDocument();
  expect(screen.getByText(/Current access on PlayStation isn't verified/)).toBeVisible();
});
it("does not claim a discovery is unowned everywhere", () => {
  render(<DecisionCard item={{ ...item(), pool: "unowned" }} runId="discovery-run" />);
  expect(screen.getByText("Not found in connected library or history")).toBeVisible();
  expect(screen.queryByText("Not in your library")).not.toBeInTheDocument();
});
it("renders persisted impression identity, plain ownership and a fixed Steam CTA without diagnostics", () => {
  const i = item();
  render(<DecisionCard item={i} runId={runFixture().run.run_id} />);
  expect(screen.getByTestId("decision-card")).toHaveAttribute(
    "data-impression-id",
    i.impression_id,
  );
  expect(screen.getByText("In connected library or history")).toBeVisible();
  expect(screen.getByRole("link", { name: "Check on Steam" })).toHaveAttribute(
    "href",
    "https://store.steampowered.com/app/10",
  );
  expect(screen.queryByText(/confidence|\d+%|HIGH/)).not.toBeInTheDocument();
  expect(screen.queryByText(/coverage|Evidence support|not assessed/i)).not.toBeInTheDocument();
});
it("keeps unknown membership separate from discovery and has a useful broken-cover fallback", () => {
  const i = { ...item(), pool: "unknown" as const, ownership_label: "Library membership unknown" };
  render(<DecisionCard item={i} runId={runFixture().run.run_id} />);
  expect(screen.getByText("Library status unknown")).toBeVisible();
  fireEvent.error(screen.getByAltText(i.name));
  fireEvent.error(screen.getByAltText(i.name));
  expect(screen.getByText(`${i.name} · cover unavailable`)).toBeVisible();
});
it("omits external action for an invalid app ID", () => {
  render(<DecisionCard item={{ ...item(), app_id: NaN }} runId={runFixture().run.run_id} />);
  expect(screen.queryByRole("link")).not.toBeInTheDocument();
});
const overlap = (appIds: number[]): RunItem => ({
  ...item(),
  shown_reason: `Shares roguelike catalog tags or facets with played titles: ${appIds
    .map((id) => `Steam app ${id}`)
    .join(", ")}.`,
  reasons: [
    `Shares roguelike catalog tags or facets with played titles: ${appIds
      .map((id) => `Steam app ${id}`)
      .join(", ")}.`,
  ],
  explanation: {
    strength: "supported",
    facts: [
      {
        kind: "played_tag_overlap",
        source: "observed_play",
        app_ids: appIds,
        detail: { facet: "roguelike" },
      },
    ],
  },
});
it("names cited played games from verified titles instead of numeric app IDs", () => {
  render(
    <DecisionCard
      item={overlap([17460, 620])}
      runId={runFixture().run.run_id}
      citedTitles={{ "17460": "Mass Effect", "620": "Portal 2" }}
    />,
  );
  expect(
    screen.getAllByText(
      "Shares roguelike with games you've played, like Mass Effect and Portal 2.",
    )[0],
  ).toBeVisible();
  expect(document.body.textContent).not.toMatch(/Steam app \d+/);
});
it("falls back to a count, never invented names, when titles are unavailable", () => {
  render(<DecisionCard item={overlap([17460, 620, 400])} runId={runFixture().run.run_id} />);
  expect(screen.getAllByText("Shares roguelike with 3 games you've played.")[0]).toBeVisible();
  expect(document.body.textContent).not.toMatch(/Steam app \d+|17460/);
});
it.each(["lead", "alternative", "compact"] as const)(
  "%s cards fall back from the portrait capsule to the header before the text placeholder",
  (variant) => {
    const i = item();
    render(<DecisionCard item={i} runId={runFixture().run.run_id} variant={variant} />);
    expect(screen.getByAltText(i.name)).toHaveAttribute(
      "src",
      expect.stringMatching(/library_600x900\.jpg$/),
    );
    fireEvent.error(screen.getByAltText(i.name));
    expect(screen.getByAltText(i.name)).toHaveAttribute(
      "src",
      expect.stringMatching(/header\.jpg$/),
    );
    fireEvent.error(screen.getByAltText(i.name));
    expect(screen.getByText(`${i.name} · cover unavailable`)).toBeVisible();
  },
);

it("names console-only source games without inventing a Steam link for them", () => {
  render(
    <DecisionCard
      item={{
        ...item(),
        shown_reason: "Shared interests",
        explanation: {
          facts: [
            {
              kind: "played_tag_overlap",
              app_ids: [],
              detail: { facet: "soulslike", source_titles: ["Bloodborne"] },
            },
          ],
        },
      }}
      runId="native-history"
    />,
  );
  expect(
    screen.getByText("Shares soulslike with games you've played, like Bloodborne."),
  ).toBeVisible();
  expect(screen.queryByRole("link", { name: "Bloodborne" })).toBeNull();
  fireEvent.click(screen.getByText("Why this pick"));
  expect(screen.getByText("Based on: Bloodborne.")).toBeVisible();
});

const nativeItem = (): RunItem => ({
  ...item(),
  app_id: -101,
  name: "Bloodborne",
  catalog_id: "playstation:bloodborne",
  platforms: ["PS4"],
  steam_app_id: null,
  cover_url: null,
  store_links: [
    { provider: "playstation", url: "https://www.playstation.com/en-gb/games/bloodborne/" },
  ],
});
const identity = () => structuredClone(wire.catalog_identity) as CatalogIdentity;
it("keeps Hyperion identity rows inside the collapsed Advanced details", () => {
  const value = identity();
  const { container } = render(
    <DecisionCard item={item()} runId="identity" catalogIdentity={value} />,
  );
  const id = screen.getByText(value.hyperion_game_id);
  expect(id).not.toBeVisible();
  expect(screen.getByText("Advanced details").closest("details")).not.toHaveAttribute("open");
  fireEvent.click(screen.getByText("Why this pick"));
  fireEvent.click(screen.getByText("Advanced details"));
  expect(id).toBeVisible();
  expect(screen.getByText(value.releases[0].hyperion_release_id)).toBeVisible();
  expect(screen.getByText(/Steam app 10/)).toBeVisible();
  expect(screen.getByText(/Hyperion PlayStation catalog alias/)).toBeVisible();
  // IDs are text only: identity rows never construct store links.
  expect(container.querySelectorAll("[data-testid='catalog-identity'] a")).toHaveLength(0);
});
it("never turns a native identity into a Steam link or Sony claim", () => {
  const value = identity();
  value.legacy_app_ids = [-101];
  value.releases = [value.releases[1]];
  const { container } = render(
    <DecisionCard item={nativeItem()} runId="native-identity" catalogIdentity={value} />,
  );
  fireEvent.click(screen.getByText("Why this pick"));
  fireEvent.click(screen.getByText("Advanced details"));
  expect(screen.getByText(value.hyperion_game_id)).toBeVisible();
  expect(screen.getByText(/PS5/, { selector: "[data-testid='catalog-identity'] *" })).toBeVisible();
  expect(container.innerHTML).not.toMatch(/steampowered|steamstatic|Sony product/);
});
it("renders a native console card with verified availability and no invented Steam assets", () => {
  const { container } = render(<DecisionCard item={nativeItem()} runId="native" variant="lead" />);
  expect(screen.getByRole("heading", { name: "Bloodborne" })).toBeVisible();
  expect(screen.getByText("PS4")).toBeVisible();
  expect(screen.getByRole("link", { name: "View on PlayStation" })).toHaveAttribute(
    "href",
    "https://www.playstation.com/en-gb/games/bloodborne/",
  );
  expect(screen.getByText("Bloodborne · cover unavailable")).toBeVisible();
  expect(container.querySelector("img, source")).toBeNull();
  expect(container.innerHTML).not.toMatch(/steamstatic|steampowered|PC · Steam/);
  expect(screen.getByText("Why this pick").closest("details")).not.toHaveAttribute("open");
});
it("shows both verified offers on one game without treating history as current access", () => {
  render(
    <DecisionCard
      item={{
        ...nativeItem(),
        app_id: 1817070,
        catalog_id: "steam:1817070",
        name: "Marvel’s Spider-Man Remastered",
        steam_app_id: 1817070,
        platforms: ["PC", "PS5"],
        store_links: [
          { provider: "steam", url: "https://store.steampowered.com/app/1817070" },
          {
            provider: "playstation",
            url: "https://www.playstation.com/en-gb/games/marvels-spider-man-remastered/",
          },
        ],
        explanation: { library_sources: ["playstation"] },
      }}
      runId="mixed"
    />,
  );
  expect(screen.getAllByTestId("decision-card")).toHaveLength(1);
  expect(screen.getByText("PC · PS5")).toBeVisible();
  expect(screen.getByRole("link", { name: "Check on Steam" })).toBeVisible();
  expect(screen.getByRole("link", { name: "View on PlayStation" })).toBeVisible();
  expect(screen.getByText(/Current access on PlayStation isn't verified/)).toBeVisible();
});
it.each([
  "javascript:alert(1)",
  "http://www.playstation.com/en-gb/games/bloodborne/",
  "https://www.playstation.com.evil.test/game",
  "https://www.playstation.com@evil.test/game",
  "https://store.steampowered.com/app/10",
  "https://www.playstation.com:8443/game",
])("does not turn an unsafe or mismatched PlayStation destination into a link: %s", (url) => {
  render(
    <DecisionCard
      item={{ ...nativeItem(), store_links: [{ provider: "playstation", url }] }}
      runId="unsafe"
    />,
  );
  expect(screen.queryByRole("link")).toBeNull();
});
it("uses sourced console artwork and falls back to the title when it fails", () => {
  render(
    <DecisionCard
      item={{
        ...nativeItem(),
        cover_url: "https://gmedia.playstation.com/is/image/SIEPDC/bloodborne.jpg",
      }}
      runId="art"
      variant="lead"
    />,
  );
  expect(screen.getByAltText("Bloodborne")).toHaveAttribute(
    "src",
    "https://gmedia.playstation.com/is/image/SIEPDC/bloodborne.jpg",
  );
  fireEvent.error(screen.getByAltText("Bloodborne"));
  expect(screen.getByText("Bloodborne · cover unavailable")).toBeVisible();
});
it("keeps native records without offer metadata neutral", () => {
  const { container } = render(<DecisionCard item={{ ...item(), app_id: -101 }} runId="missing" />);
  expect(screen.queryByRole("link")).toBeNull();
  expect(container.innerHTML).not.toMatch(/steamstatic|steampowered|PC · Steam/);
});
it("resolves signed catalog citations to actual game names", () => {
  render(
    <DecisionCard item={overlap([-101])} runId="citation" citedTitles={{ "-101": "Bloodborne" }} />,
  );
  expect(
    screen.getByText("Shares roguelike with games you've played, like Bloodborne."),
  ).toBeVisible();
  expect(document.body.textContent).not.toMatch(/Steam app -101/);
});

it.each([
  "javascript:alert(1)",
  "https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/-101/header.jpg",
])("does not load unsafe or misattributed native artwork: %s", (cover_url) => {
  const { container } = render(
    <DecisionCard item={{ ...nativeItem(), cover_url }} runId="unsafe-art" />,
  );
  expect(container.querySelector("img, source")).toBeNull();
});
it.each([
  "javascript:alert(1)",
  "https://evil.test/app/10",
  "https://store.steampowered.com/app/-101",
  "https://store.steampowered.com/app/100",
  "https://store.steampowered.com.evil.test/app/10",
])("does not replace an invalid explicit Steam offer with a guessed link: %s", (url) => {
  render(
    <DecisionCard
      item={{ ...item(), store_links: [{ provider: "steam", url }] }}
      runId="unsafe-steam"
    />,
  );
  expect(screen.queryByRole("link")).toBeNull();
});

it("preserves Steam links, labels and artwork for old reports with serialized metadata defaults", () => {
  const { container } = render(
    <DecisionCard
      item={{
        ...item(),
        catalog_id: null,
        steam_app_id: null,
        platforms: [],
        store_links: [],
        cover_url: null,
      }}
      runId="old-defaults"
    />,
  );
  expect(screen.getByText("PC")).toBeVisible();
  expect(screen.getByRole("link", { name: "Check on Steam" })).toHaveAttribute(
    "href",
    "https://store.steampowered.com/app/10",
  );
  expect(container.querySelector("img")).toHaveAttribute(
    "src",
    "https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/10/library_600x900.jpg",
  );
});
it.each([
  ["all", "View on PlayStation", "https://www.playstation.com/en-gb/games/bloodborne/"],
  ["playstation", "View on PlayStation", "https://www.playstation.com/en-gb/games/bloodborne/"],
  ["pc", "Check on Steam", "https://store.steampowered.com/app/10"],
] as const)(
  "uses the %s platform's primary destination for combined offers",
  (platform, name, href) => {
    const { container } = render(
      <DecisionCard
        platform={platform}
        item={{
          ...nativeItem(),
          app_id: 10,
          catalog_id: "steam:10",
          steam_app_id: 10,
          platforms: ["PC", "PS4"],
          store_links: [
            { provider: "steam", url: "https://store.steampowered.com/app/10" },
            ...nativeItem().store_links!,
          ],
        }}
        runId="primary-link"
      />,
    );
    expect(screen.getAllByRole("link")[0]).toHaveAccessibleName(name);
    expect(container.querySelector("a")).toHaveAttribute("href", href);
    expect(screen.getAllByRole("link")).toHaveLength(2);
  },
);
