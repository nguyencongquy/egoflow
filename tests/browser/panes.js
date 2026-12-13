async page => {
  // Playwright CLI, isolated parking-lot sample. Never save an annotation.
  if (!page.url().endsWith("#/scenes/sample-scene-0003")) throw new Error("Open the sample parking lot");
  const find = selector => page.locator(selector);
  const click = selector => find(selector).click({ timeout: 4000 });
  const check = (ok, message) => { if (!ok) throw new Error(message); };
  const original = page.viewportSize();
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await find(".track-item").first().waitFor({ state: "visible", timeout: 5000 });
  if (await find("#btn-cancel-draft").isVisible()) throw new Error("Unfinished edit");
  await find(".track-item").nth(1).click();
  const choice = find("#camera-choice");
  const grid = find("#rgb-grid");
  const tiles = grid.locator("[data-camera]");
  check(await choice.inputValue() === "" && await tiles.count() === 6, "Six cameras on entry");
  check(await grid.locator("[data-unavailable]").count() === 6, "Six missing images on LiDAR-only frames");
  check(await grid.locator("[role=button]").count() === 0, "Missing cameras are not interactive");
  await choice.selectOption("measurements");
  await find(".lidar-readout dl").waitFor({ state: "visible", timeout: 4000 });
  check(await choice.isVisible() && !await grid.isVisible(), "Optional box measurements");
  await choice.selectOption("");
  check(await tiles.count() === 6 && await grid.isVisible(), "Return to six cameras");
  const sizes = [[1024, 700], [1280, 720], [1440, 900], [1920, 938]];
  let layouts = 0;
  const settled = () => page.evaluate(() => new Promise(resolve =>
    requestAnimationFrame(() => requestAnimationFrame(() => resolve(true)))));
  try {
    for (const [width,height] of sizes) {
      await page.setViewportSize({ width, height });
      for (const layout of ["classic","lidar","wide"]) {
        await find("#pane-layout").selectOption(layout);
        await settled();
        const issues = await page.evaluate(() => {
          const issues = [];
          const rect = s => document.querySelector(s).getBoundingClientRect();
          const wrap = rect("#three-wrap");
          const canvas = rect("#three-mount canvas");
          const toolbar = rect(".lidar-controls");
          if (Math.abs(canvas.height - wrap.height) > 1 || toolbar.top < canvas.top || toolbar.bottom > canvas.bottom)
            issues.push("LiDAR overlay");
          const modes = rect(".lidar-tools");
          const gap = document.elementFromPoint(modes.right + 2, modes.top + modes.height / 2);
          if (!gap?.matches("#three-mount canvas")) issues.push("toolbar gap blocks canvas");
          const cameras = [...document.querySelectorAll("#rgb-grid [data-camera]")];
          if (cameras.length !== 6 || cameras.some(tile => !tile.clientHeight || !tile.clientWidth))
            issues.push("camera grid");
          if (cameras[0]?.offsetTop !== cameras[2]?.offsetTop || cameras[3]?.offsetTop <= cameras[0]?.offsetTop)
            issues.push("camera rows");
          for (const el of document.querySelectorAll(".pane-header, .lidar-controls")) {
            if (el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1)
              issues.push(el.className);
          }
          for (const el of document.querySelectorAll(".pane-source canvas:not([hidden]), #three-mount canvas")) {
            if (!el.clientWidth || !el.clientHeight) issues.push("empty canvas");
          }
          return issues;
        });
        check(!issues.length, [width,layout,issues].join(" "));
        layouts++;
      }
    }
    await page.setViewportSize({ width: 1280, height: 720 });
    await click("#lidar-views-button");
    await find("#lidar-preset").selectOption("top");
    await click("[data-lidar-rotate='15']");
    await page.keyboard.press("Escape");
    await click("#lidar-reset");
    check(await find("#lidar-preset").inputValue() === "perspective", "LiDAR reset");
    await click("#lidar-settings-button");
    check(await find("#lidar-settings").isVisible(), "LiDAR settings");
    await page.keyboard.press("Escape");
    for (const pane of ["top", "front", "side"]) {
      const base = '[data-pane="' + pane + '"] ';
      await click(base + ".orbit-btn");
      check(await find(base + "canvas.orbit").isVisible(), "Orbit " + pane);
      await click(base + ".pane-reset");
      check(!await find(base + "canvas.orbit").count(), "Back to editing " + pane);
      await click(base + ".pane-expand");
      check(await find(".pane-maximized").getAttribute("data-pane") === pane, "Expand " + pane);
      await click(base + ".pane-expand");
    }
    check(!await find("#btn-cancel-draft").isVisible(), "View changes must not create drafts");
  } finally {
    if (original) await page.setViewportSize(original);
  }
  // Simulate camera tiles only in this browser. The sample itself has no RGB frames.
  const framePath = "**/api/scenes/sample-scene-0003/frames/0?*";
  const cameraPath = "**/api/scenes/sample-scene-0003/frames/0/camera/*";
  const cameras = ["CAM_FRONT_LEFT","CAM_FRONT","CAM_FRONT_RIGHT","CAM_BACK_LEFT","CAM_BACK"];
  const sample = async route => {
    const response = await route.fetch();
    const data = await response.json();
    data.frame.camera_channels = cameras;
    await route.fulfill({ response, json: data });
  };
  const image = route => route.fulfill({
    contentType: "image/svg+xml",
    body: '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="450"><rect width="800" height="450" fill="#476776"/><path d="M0 0L800 450M800 0L0 450M400 0V450M0 225H800" stroke="white" stroke-width="3"/></svg>',
  });
  await page.route(framePath, sample);
  await page.route(cameraPath, image);
  try {
    await page.reload();
    await tiles.first().waitFor({state: "visible", timeout: 5000});
    check(await tiles.count() === 6 && await choice.inputValue() === "", "Six cameras with RGB");
    await choice.selectOption("auto");
    check(await tiles.count() === 1, "Follow selected track");
    const canvas = page.locator("#rgb-grid canvas").first();
    await canvas.waitFor({ state: "visible", timeout: 4500 });
    await page.waitForFunction(() => document.querySelector("#rgb-grid canvas")?.width === 800, null, { timeout: 4000 });
    const box = await canvas.boundingBox();
    const x = box.x + box.width * 0.72;
    const y = box.y + box.height * 0.35;
    await page.mouse.move(x, y);
    await page.mouse.wheel(0, -290);
    await page.waitForFunction(() => document.querySelector("#rgb-grid canvas").getBoundingClientRect().width >
      document.querySelector("#rgb-grid [data-camera]").clientWidth * 1.2, null, { timeout: 3000 });
    const zoom = await canvas.boundingBox();
    check(Math.abs(zoom.x + zoom.width * 0.72 - x) < 2 && Math.abs(zoom.y + zoom.height * 0.35 - y) < 2,
      "RGB zoom should stay under the pointer");
    await page.mouse.down();
    await page.mouse.move(x - 12, y + 8, { steps: 3 });
    await page.mouse.up();
    const pan = await canvas.boundingBox();
    check(Math.abs(pan.x - zoom.x + 12) < 2 && Math.abs(pan.y - zoom.y - 8) < 2, "RGB pan");
    await click('[data-pane="rgb"] .pane-reset');
    check(Math.abs((await canvas.boundingBox()).width - box.width) < 1, "RGB reset");
    await click("#rgb-points");
    await click("#rgb-boxes");
    await find("#camera-choice").selectOption("");
    check(await find("#rgb-grid [data-camera]").count() === 6, "Camera grid");
    check(await find("#rgb-grid [data-unavailable]").count() === 1, "Missing channel");
    await find("#rgb-grid [data-camera=CAM_FRONT]").press("Enter");
    await find("#camera-strip.zoom").waitFor({ state: "visible", timeout: 4000 });
    await click("#zoom-out");
    check(await find("#rgb-grid [role=button]").count() === 5, "Return to camera grid");
    await choice.selectOption("measurements");
    await find("#pane-layout").selectOption("classic");
    check(await choice.inputValue() === "measurements", "Changing layout preserves user choice");
    await click("#workspace-toolbar button:has-text('Đặt lại')");
    check(await choice.inputValue() === "" && await tiles.count() === 6, "Reset restores all cameras");
    cameras.push("CAM_BACK_RIGHT");
    await page.reload();
    await page.waitForFunction(() => document.querySelectorAll('#rgb-grid canvas[width="800"]').length === 6,
      null, { timeout: 6000 });
    const channels = await tiles.evaluateAll(nodes => nodes.map(tile => tile.dataset.camera));
    check(channels.join() === cameras.join(), "Camera order");
    check(await grid.locator("[role=button]").count() === 6, "All six feeds are interactive");
    check(!errors.length, JSON.stringify(errors));
    return { layouts, camera: "zoom, pan, reset, overlays and 0/5/6 channels", errors };
  } finally {
    await page.unroute(framePath, sample);
    await page.unroute(cameraPath, image);
    await page.reload();
  }
}
