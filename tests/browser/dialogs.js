async page => {
  // Use the editable parking-lot sample. Block writes during validation and cancellation tests.
  if (!page.url().endsWith("#/scenes/sample-scene-0003")) throw new Error("Open parking lot sample");
  const original = page.viewportSize();
  const find = selector => page.locator(selector);
  const check = (ok, message) => { if (!ok) throw new Error(message); };
  const click = selector => find(selector).click({timeout: 3500});
  const escape = () => page.keyboard.press("Escape");
  const errors = [];
  const error = exception => errors.push(exception.message);
  await find(".track-item").first().waitFor({state: "visible", timeout: 5000});
  if (await find("#btn-cancel-draft").isVisible() || await find("#btn-tool-draw").isDisabled())
    throw new Error("Use a fresh, editable scene");
  const initialRole = await find("#select-role").inputValue();
  const sceneUrl = "**/api/scenes/sample-scene-0003";
  const approvedScene = async route => {
    const response = await route.fetch();
    const data = await response.json();
    data.scene.status = "approved";
    await route.fulfill({response, json: data});
  };
  const initialTheme = await find("body").getAttribute("data-theme");
  const api = "**/api/scenes/sample-scene-0003/**";
  let unblock;
  const delayed = new Promise(resolve => { unblock = resolve; });
  let previewReturned;
  const finished = new Promise(resolve => { previewReturned = resolve; });
  const routeHandler = async route => {
    const req = route.request();
    if (req.method() !== "GET") {
      errors.push("Unexpected write to " + req.url());
      return route.abort();
    }
    if (req.url().endsWith("/export?format=nuscenes")) {
      await delayed;
      await route.fulfill({json: {sha256: "late", payload: {late: true}}});
      previewReturned();
    } else await route.continue();
  };
  await page.route(api, routeHandler);
  page.on("pageerror", error);
  const checkBounds = async selector => {
    await find(selector).waitFor({state: "visible", timeout: 4000});
    const fits = await find(selector).evaluate(el => {
      const rect = el.getBoundingClientRect();
      return rect.top >= -1 && rect.left >= -1 && rect.right <= innerWidth + 1 &&
        rect.bottom <= innerHeight + 1 && el.scrollWidth <= el.clientWidth + 1;
    });
    check(fits, "Out of bounds " + selector);
  };
  try {
    await page.setViewportSize({width:1280,height:720});
    await find(".track-item").nth(1).click();
    const frame = await find("#timeline-frame-label").innerText();
    await click("#btn-delete-box");
    await checkBounds("#dialog-confirm");
    await page.keyboard.press("ArrowRight");
    await escape();
    check(!await find("#dialog-confirm").isVisible(), "Dismiss confirmation");
    check(await find("#timeline-frame-label").innerText() === frame, "Frame changed under dialog");
    await click("#track-more > summary");
    for (const [button, modal] of [
      ["split", "track-modal"], ["merge", "track-modal"], ["resolve-reid", "reid"],
      ["delete-track", "confirm"], ["mark-absence", "absence"],
    ]) {
      await click("#btn-op-" + button);
      await checkBounds("#dialog-" + modal);
      if (modal === "absence") {
        await find("#absence-start").fill("5");
        await find("#absence-end").fill("2");
        await click("#absence-submit");
        check(await find("#dialog-absence .dialog-feedback").isVisible(), "Invalid range");
      }
      await click("#dialog-" + modal + " .modal-actions [data-close-dialog]");
    }
    await click("#tab-qa");
    await click("#btn-new-issue");
    await find("#issue-comment").fill("   ");
    await click("#issue-submit");
    check(await find("#dialog-issue .dialog-feedback").isVisible(), "Blank comment");
    await page.setViewportSize({width:390,height:470});
    await checkBounds("#dialog-issue");
    await escape();
    await page.setViewportSize({width:1024,height:700});
    for (const [button, popup] of [
      ["#btn-open-audit", "#dialog-audit"], ["#section-options", "#section-settings"],
      ["#lidar-views-button", "#lidar-views"], ["#lidar-settings-button", "#lidar-settings"],
    ]) {
      await click(button);
      await checkBounds(popup);
      if (popup === "#lidar-settings") {
        await find("#lidar-size").press("End");
        await find("#lidar-brightness").press("Home");
        check((await find("#lidar-settings output").first().innerText()).includes("4"), "Size label");
        await click("#lidar-settings button[type=reset]");
        check(await find("#lidar-size").inputValue() === "1.5", "Reset point size");
        check(await find("#lidar-brightness").inputValue() === "1", "Reset brightness");
        check((await find("#lidar-settings output").last().innerText()) === "100%", "Reset text");
      }
      await escape();
    }
    const settings = "[popovertarget=workspace-settings]";
    await click(settings);
    await checkBounds("#workspace-settings");
    await click("#btn-theme-toggle");
    check(await find("body").getAttribute("data-theme") !== initialTheme, "Toggle theme");
    await click("#btn-shortcuts");
    await checkBounds("#dialog-shortcuts");
    check(!await find("#workspace-settings").isVisible(), "Close settings on help");
    await escape();
    await click(settings);
    await click("#btn-theme-toggle");
    await escape();
    await click("#btn-open-export");
    await checkBounds("#dialog-export");
    await find("#btn-export-download:enabled").waitFor({state:"visible", timeout:4000});
    const start = page.waitForRequest("**/export?format=nuscenes", {timeout:3000});
    await click("[data-export-fmt=nuscenes]");
    await start;
    check(await find("#btn-export-download").isDisabled(), "Download locked while loading");
    await click("[data-export-fmt=audit]");
    await find("#btn-export-copy:enabled").waitFor({state:"visible", timeout:4000});
    const preview = await find("#export-json-code").innerText();
    unblock();
    await finished;
    await page.waitForTimeout(100);
    check(await find("#export-json-code").innerText() === preview, "Stale format replaced preview");
    await escape();
    // Simulate an approved sample to test the reviewer's reason dialog without a transition.
    await page.route(sceneUrl, approvedScene);
    await click(settings);
    await find("#select-role").selectOption(initialRole === "reviewer" ? "admin" : "reviewer");
    await escape();
    await click("#studio-workflow-actions button:has-text('Reopen')");
    await checkBounds("#dialog-reason");
    check(await find("#reason-input").evaluate(e => e.required), "Reason required to reopen");
    await escape();
    check(errors.length === 0, JSON.stringify(errors));
    return {dialogs: 8, popovers: 4, errors, exportRace: "passed"};
  } finally {
    unblock();
    await page.unroute(sceneUrl, approvedScene);
    await page.unroute(api, routeHandler);
    page.off("pageerror", error);
    if (original) await page.setViewportSize(original);
    await escape();
    if (await find("#select-role").inputValue() !== initialRole) {
      await click("[popovertarget=workspace-settings]");
      await find("#select-role").selectOption(initialRole);
      await escape();
    }
    if (await find("body").getAttribute("data-theme") !== initialTheme) {
      await click("[popovertarget=workspace-settings]");
      await click("#btn-theme-toggle");
      await escape();
    }
  }
}
