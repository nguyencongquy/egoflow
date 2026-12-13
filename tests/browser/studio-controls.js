async (page) => {
  // Start on the claimed parking-lot sample. Only navigation and unsaved edits are exercised.
  if (!page.url().endsWith("#/scenes/sample-scene-0003")) throw new Error("Open sample parking lot");
  const find = (selector) => page.locator(selector);
  const click = (selector) => find(selector).click({ timeout: 3000 });
  const assert = (ok, message) => { if (!ok) throw new Error(message); };
  const nav = (label) => '.frame-navigator button[aria-label="' + label + '"]';
  const rows = find(".track-item");
  const frame = (n) => page.waitForFunction(
    (index) => document.querySelectorAll(".frame-cell")[index]?.classList.contains("is-active"),
    n, { timeout: 4000 },
  );
  const original = page.viewportSize();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await rows.first().waitFor({ state: "visible", timeout: 5000 });
  if (await find("#btn-cancel-draft").isVisible() || await find("#btn-tool-draw").isDisabled())
    throw new Error("Use a freshly opened editable sample");
  const sizes = [[1920,938], [1440,900], [1280,720], [1024,700], [820,720]];
  try {
    await frame(0);
    assert(await find("#btn-focus-box").isDisabled(), "Focus requires a selection");
    assert(await find(nav("Previous frame")).isDisabled(), "First frame");
    await click(nav("Next frame"));
    await frame(1);
    await click(nav("Previous frame"));
    await frame(0);
    const input = find(".frame-navigator input");
    await input.fill("11");
    await input.press("Enter");
    await frame(11);
    assert(await find(nav("Next frame")).isDisabled(), "Last frame");
    await input.fill("3");
    await input.press("Escape");
    assert((await input.inputValue()) === "11", "Discard typed frame");
    await input.fill("0");
    await input.press("Enter");
    await frame(0);
    for (const [width, height] of sizes) {
      await page.setViewportSize({ width, height });
      const top = await find("#workspace-grid").boundingBox();
      await click("#btn-tool-draw");
      const active = async () => find("[data-tool][aria-pressed=true]").getAttribute("data-tool");
      assert(await active() === "draw", "Select drawing");
      assert((await find("#workspace-grid").boundingBox()).y === top.y, "Canvas shifted " + width);
      await page.keyboard.press("i");
      assert(await active() === "pin", "Pin shortcut");
      await page.keyboard.press("Escape");
      assert(await active() === "select", "Return to selection");
      const overflow = await page.evaluate(() =>
        ["#top-bar", ".top-bar-right", "#workspace-toolbar", ".viewport-bar"].filter((s) => {
          const node = document.querySelector(s);
          return node.scrollWidth > node.clientWidth + 2 || node.scrollHeight > node.clientHeight + 2;
        }),
      );
      assert(!overflow.length, width + " overflow " + overflow);
    }
    await page.setViewportSize({ width: 1280, height: 720 });
    await rows.nth(1).click();
    assert(await find("#btn-focus-box").isEnabled(), "Focus selected box");
    await click("#btn-track-occluded");
    assert(await find("#workspace-save-state").getAttribute("data-dirty") === "true", "Draft status");
    await click("#btn-cancel-draft");
    assert(await find("#workspace-save-state").getAttribute("data-dirty") === "false", "Synced status");
    const toggle = '[aria-controls="workspace-sidebar"]';
    await click(toggle);
    assert(!await find("#workspace-sidebar").isVisible(), "Collapse");
    await click(toggle);
    assert(await find("#workspace-sidebar").isVisible(), "Expand");
    await find("#pane-layout").selectOption("classic");
    await click("#workspace-toolbar button:has-text('Reset')");
    assert(await find("#pane-layout").inputValue() === "wide", "Restore layout");
    await click("#workspace-toolbar button:has-text('Keyboard shortcuts')");
    assert(await find("#dialog-shortcuts").isVisible(), "Open help");
    await page.keyboard.press("Escape");
    await click('[popovertarget="workspace-settings"]');
    assert(await find("#workspace-settings").isVisible(), "Open settings");
    await page.keyboard.press("Escape");
    assert(!errors.length, JSON.stringify(errors));
    return { widths: sizes.map(([width]) => width), errors };
  } finally {
    if (original) await page.setViewportSize(original);
  }
}
