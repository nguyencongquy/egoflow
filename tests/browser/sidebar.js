async (page) => {
  // Use an isolated, claimed parking-lot sample at F0. All edits here stay in draft.
  if (!page.url().endsWith("#/scenes/sample-scene-0003")) throw new Error("Open the sample parking lot");
  const mode = page.locator("#studio-status-cell");
  await page.locator("#track-list .track-item").first().waitFor({ state: "visible", timeout: 5000 });
  if (
    (await mode.getAttribute("data-status")) !== "in_labeling" ||
    (await page.locator("#btn-cancel-draft").isVisible())
  )
    throw new Error("Use an editable scene without a pending draft");
  const check = (ok, message) => {
    if (!ok) throw new Error(message);
  };
  const click = (selector) => page.locator(selector).click({ timeout: 3000 });
  const rows = page.locator("#track-list .track-item");
  const search = page.locator("#track-filter-input");
  const filter = page.locator("#class-filter-select");
  const original = page.viewportSize();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const statuses = [];
  try {
    await page.setViewportSize({ width: 1280, height: 720 });
    const divider = page.locator(".list-divider");
    const height = async () => (await page.locator(".workspace-tracks").boundingBox()).height;
    const before = await height();
    await divider.press("ArrowDown");
    check((await height()) > before, "Increase list height");
    await divider.press("Home");
    check(Math.abs((await height()) - before) < 2, "Reset list height");
    await page.locator("#tracks-in-frame").check();
    await search.fill("Car #4");
    check((await rows.count()) === 1, "Name search");
    await filter.selectOption({ index: 1 });
    check((await rows.count()) === 0, "Combined filters");
    await click(".track-empty button");
    check((await rows.count()) === 5, "Reset results");
    check(!(await page.locator("#tracks-in-frame").isChecked()), "Reset frame scope");
    await rows.last().click();
    check((await page.locator("#insp-track-id").innerText()).includes("#5"), "Selection");
    await rows.nth(1).click();
    check((await page.locator(".track-item[aria-pressed=true]").count()) === 1, "Unique selection");
    const settings = page.locator("#toggle-auto-interp-active");
    for (const tab of ["classes", "segments", "qa", "tracks"]) {
      await click("#tab-" + tab);
      check(await page.locator("#panel-" + tab).isVisible(), tab);
    }
    for (const selector of [".geometry", ".motion-settings", "#track-more"]) {
      await click(selector + " > summary");
      check(await page.locator(selector + "[open]").isVisible(), selector);
      await click(selector + " > summary");
    }
    await click("#btn-track-occluded");
    check(await settings.isDisabled(), "Draft must not change interpolation settings");
    check(await page.locator("#btn-cancel-draft").isVisible(), "Undo action");
    await click("#btn-cancel-draft");
    check(await settings.isEnabled(), "Revert draft");
    check((await page.locator("#insp-visibility").inputValue()) === "full", "Visibility restored");
    for (const [width, height] of [
      [1280, 720],
      [1440, 900],
      [1920, 938],
      [1024, 700],
    ]) {
      await page.setViewportSize({ width, height });
      await page.evaluate(
        () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve(true)))),
      );
      const checkLayout = await page.locator("#workspace-sidebar").evaluate((rail) => {
        const issues = [];
        const bounds = rail.getBoundingClientRect();
        for (const sel of [
          "#track-list",
          ".studio-right",
          ".workspace-keyframe-actions",
          ".quick-actions",
          "#panel-tracks",
        ]) {
          const el = rail.querySelector(sel);
          if (el.scrollWidth > el.clientWidth + 1) issues.push(sel);
        }
        const footer = rail.querySelector("#workspace-keyframe-actions").getBoundingClientRect();
        if (footer.bottom > bounds.bottom + 1 || footer.height < 30) issues.push("anchor actions");
        if (rail.querySelector("#insp-class").getBoundingClientRect().bottom > footer.top)
          issues.push("class field");
        return issues;
      });
      statuses.push([width, checkLayout]);
      check(!checkLayout.length, JSON.stringify(statuses));
    }
    check(!errors.length, JSON.stringify(errors));
    return { viewports: statuses.length, tracks: await rows.count(), errors };
  } finally {
    if (original) await page.setViewportSize(original);
  }
}
