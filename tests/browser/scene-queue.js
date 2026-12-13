async page => {
  // Run in a fresh Studio tab with sample scenes. Never claim or edit a scene.
  const rows = page.locator("#queue-tbody tr");
  await rows.first().waitFor({ state: "visible" });
  await page.evaluate(() => document.fonts.ready.then(() => true));
  const original = page.viewportSize();
  const widths = [1500, 1280, 1024, 901, 820, 610, 390, 320];
  try {
    for (const width of widths) {
      await page.setViewportSize({ width, height: 820 });
      const issues = await page.evaluate(() => {
        const failures = [];
        if (document.body.getBoundingClientRect().height < innerHeight) failures.push("short background");
        if (document.querySelectorAll("#view-queue h1").length !== 1) failures.push("queue heading");
        if (document.documentElement.scrollWidth > innerWidth) failures.push("page overflow");
        for (const selector of ["#view-queue", "#queue-table-wrap", ".queue-toolbar", ".queue-actions"]) {
          const el = document.querySelector(selector);
          if (!el || el.scrollWidth > el.clientWidth) failures.push(selector);
        }
        for (const button of document.querySelectorAll(".scene-action button")) {
          const rect = button.getBoundingClientRect();
          if (!rect.width || rect.left < 0 || rect.right > innerWidth) failures.push("scene action");
        }
        return failures;
      });
      if (issues.length) throw new Error(`${width}px: ${issues.join(", ")}`);
    }
    const count = await rows.count();
    await page.locator("#filter-search").fill("egoflow-no-such-scene-72170");
    await page.locator(".scene-browser .empty-state").waitFor({ state: "visible" });
    await page.locator(".reset-filters").click();
    await rows.first().waitFor({ state: "visible" });
    if (await rows.count() !== count) throw new Error("Reset did not restore the scene list");
    return { widths, count };
  } finally {
    if (original) await page.setViewportSize(original);
  }
}
