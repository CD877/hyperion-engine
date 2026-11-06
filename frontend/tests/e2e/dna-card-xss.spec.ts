import {
  test,
  expect,
  login,
  ready,
  current,
  control,
  evidence,
  privateApi,
  focus,
  screenshot,
  noOverflow,
  openDisclosure,
} from "./helpers";

for (const width of [375, 1280]) {
  test.describe(`keyboard and synthetic evidence ${width}px`, () => {
    test.use({ viewport: { width, height: 900 }, reducedMotion: "reduce" });
    test("keyboard context/correction/feedback, safe native links and no horizontal overflow", async ({
      page,
      request,
    }) => {
      await login(page);
      await ready(page, request);
      // Context controls live behind the collapsed Filters disclosure.
      await openDisclosure(page, "Filters", { keyboard: true });
      // 8656cbf renamed the context controls: Discovery -> Adventurousness, Social
      // preference -> Playing with others; the tab order and the buttons are unchanged.
      const social = page.getByRole("combobox", { name: /^Playing with others/ });
      await page.getByRole("combobox", { name: /^Adventurousness/ }).focus();
      await page.keyboard.press("Tab");
      await expect(social).toBeFocused();
      await page.keyboard.press("Home");
      await page.keyboard.press("ArrowDown");
      await page.keyboard.press("Tab");
      await expect(
        page.getByRole("button", { name: "Update suggestions", exact: true }),
      ).toBeFocused();
      await page.keyboard.press("Enter");
      await expect.poll(async () => (await current(page)).run.context.social).toBe("solo");
      await expect(
        page.getByRole("button", { name: "Refresh suggestions", exact: true }),
      ).toBeEnabled();
      await noOverflow(page);
      await screenshot(page, `lead-${width}-synthetic`);
      const links = page.locator('a[href*="store.steampowered.com"]');
      expect(await links.count()).toBeGreaterThan(0);
      for (const link of await links.all()) {
        expect(await link.getAttribute("href")).toMatch(
          /^https:\/\/store\.steampowered\.com\/app\/[1-9][0-9]*\/?$/,
        );
        expect(await link.getAttribute("target")).toBe("_blank");
        expect(await link.getAttribute("rel")).toContain("noopener");
      }
      const popupPending = page.waitForEvent("popup");
      await links.first().click();
      const popup = await popupPending;
      expect(popup).not.toBe(page);
      await popup.close();
      await focus(page);
      const plan = page
        .getByTestId("decision-card")
        .first()
        .getByRole("button", { name: "Playing tonight", exact: true });
      await plan.focus();
      await page.keyboard.press("Enter");
      await expect
        .poll(async () => (await evidence(request)).workflow.A.events.intended_play ?? 0)
        .toBe(1);
      await page.goto("/dna");
      await openDisclosure(page, "Your preferences", { keyboard: true });
      const preference = page.getByRole("combobox", { name: /^Traditional 2D fighters/ });
      await preference.focus();
      await page.keyboard.press("End");
      const save = page.getByRole("button", { name: "Save corrections", exact: true });
      await save.focus();
      await page.keyboard.press("Enter");
      await expect(page.getByText(/corrections saved/i)).toBeVisible();
      await noOverflow(page);
      await expect(
        page.getByRole("heading", { name: "Your gaming profile", exact: true }),
      ).toBeVisible();
      await expect(page.getByText("Loading your gaming profile…", { exact: true })).toHaveCount(0);
      await screenshot(page, `profile-${width}-synthetic`);
      await page.getByRole("button", { name: "Delete my Hyperion data", exact: true }).focus();
      await page.keyboard.press("Enter");
      await expect(page.getByRole("checkbox", { name: /I understand this removes/ })).toBeFocused();
      await page.getByRole("button", { name: "Cancel deletion", exact: true }).focus();
      await page.keyboard.press("Enter");
      await expect(
        page.getByRole("button", { name: "Delete my Hyperion data", exact: true }),
      ).toBeFocused();
      await noOverflow(page);
    });
  });
}

test("hostile Unicode title renders as text and never creates script/image HTML", async ({
  page,
  request,
}) => {
  await login(page);
  const run = await ready(page, request);
  const hostile = run.run.items.find((item) => item.name.includes("window.__q1_xss"));
  expect(hostile).toBeDefined();
  await page.getByText(/^More to consider/).click();
  await expect(page.getByText(hostile!.name, { exact: true }).first()).toBeVisible();
  expect(await page.evaluate(() => "__q1_xss" in window)).toBe(false);
  await expect(page.locator("[onerror], a[href^='javascript:']")).toHaveCount(0);
  await expect(page.getByText(/confidence.*%|[0-9]+% (match|fit|chance)/i)).toHaveCount(0);
});

test("until-tomorrow expiry uses confirmed zone and restores eligible choices without paid spend", async ({
  page,
  request,
}) => {
  await login(page);
  await ready(page, request);
  await page.goto("/dna");
  await openDisclosure(page, "Your preferences");
  await page
    .getByRole("textbox", { name: "Confirmed IANA timezone", exact: true })
    .fill("Europe/London");
  await page.getByRole("button", { name: "Save corrections", exact: true }).click();
  await expect(page.getByText(/corrections saved/i)).toBeVisible();
  await page.goto("/decision-report");
  await expect(page.getByTestId("run-provenance")).toBeVisible();
  await expect.poll(async () => (await current(page)).freshness.matches_current_inputs).toBe(true);
  await expect(
    page.getByRole("button", { name: "Refresh suggestions", exact: true }),
  ).toBeEnabled();
  const before = await current(page);
  const card = page.getByTestId("decision-card").first();
  await card.getByText("More options", { exact: true }).click();
  await card.getByRole("combobox", { name: /^Hide for/ }).selectOption("until_tomorrow");
  await card.getByRole("button", { name: "Skip this pick", exact: true }).click();
  await expect(page.getByText(/skipped until tomorrow/).first()).toBeVisible();
  const events = await privateApi<{ events: { kind: string; expires_at: string | null }[] }>(
    page,
    `/recommend/runs/${before.run.run_id}/events`,
  );
  const expiry = events.body!.events.find((event) => event.kind === "dismissed")!.expires_at;
  expect(expiry).not.toBeNull();
  const localHour = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Europe/London",
    hour: "2-digit",
    hourCycle: "h23",
  }).format(new Date(expiry!));
  expect(localHour).toBe("00");
  // Settle the real dismissal-triggered free update before isolating its later expiry.
  await expect.poll(async () => (await current(page)).freshness.matches_current_inputs).toBe(true);
  await expect(
    page.getByRole("button", { name: "Refresh suggestions", exact: true }),
  ).toBeEnabled();
  const dismissed = await current(page);
  expect(dismissed.run.run_id).not.toBe(before.run.run_id);
  expect(dismissed.run.items.some((item) => item.app_id === before.run.lead!.app_id)).toBe(false);
  await control(request, "clock", { seconds: 86400 });
  await focus(page);
  await expect.poll(async () => (await current(page)).freshness.matches_current_inputs).toBe(true);
  const expired = await current(page);
  expect(expired.quota.used).toBe(0);
  expect(expired.run.items.some((item) => item.app_id === before.run.lead!.app_id)).toBe(true);
});
