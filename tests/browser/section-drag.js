async (page) => {
  // Start in a separate sample database, at the default wide layout, after claiming the parking-lot scene.
  // All edits are discarded with Escape. Never submit a keyframe or claim a scene.
  if (!page.url().endsWith("#/scenes/sample-scene-0003"))
    throw new Error("Open the sample parking lot in an isolated browser session first");
  if (await page.locator("#btn-cancel-draft").isVisible()) throw new Error("Unfinished edit");
  const key = (k) => page.keyboard.press(k);
  const viewport = page.viewportSize();
  try {
    await page.setViewportSize({ width: 1280, height: 720 });
    await page.locator("#track-list li").nth(1).click();
    await page.locator("#inspector-active").waitFor({ state: "visible" });
    await page.evaluate(() => document.fonts.ready.then(() => true));
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    const geom = () =>
      page
        .locator("#inspector-form input[type=number]")
        .evaluateAll((els) => Object.fromEntries(els.map((e) => [e.id.slice(5), e.valueAsNumber])));
    const orig = await geom();
    if (orig.yaw !== 90 || orig.w !== 1.9 || orig.l !== 4.55 || orig.h !== 1.7)
      throw new Error("Use the default sample-parking-lot Car #2 at F0");
    const approx = (a, b) => Math.abs(a - b) < 0.0001;
    const getBox = async (pane) =>
      page.locator("#pane-" + pane + " canvas").evaluate((e) => {
        const rect = e.getBoundingClientRect();
        return {
          x: rect.x + rect.width / 2,
          y: rect.y + rect.height / 2,
          width: e.clientWidth,
          height: e.clientHeight,
        };
      });
    const failures = [];
    let tests = 0;
    for (const [view, w, h, keyX, keyY, sx, sy] of [
      ["top", "l", "w", "y", "x", 1, -1],
      ["side", "l", "h", "y", "z", 1, 1],
      ["front", "w", "h", "x", "z", -1, 1],
      ["front", "w", "h", "x", "z", 1, 1],
    ]) {
      if (view === "front" && sx === 1) await page.locator(".face-toggle").click();
      const { x, y, width, height } = await getBox(view);
      const scale = Math.min((width * 0.66) / orig[w], (height * 0.56) / orig[h]);
      for (const a of [0, 1, -1])
        for (const b of [0, -1, 1]) {
          const dx = a === -1 ? -10 : 10,
            dy = b === 1 ? -7 : 7;
          const left = Math.round(x + (a * orig[w] * scale) / 2),
            top = Math.round(y - (b * orig[h] * scale) / 2);
          await page.mouse.move(left, top);
          await page.mouse.down();
          await page.mouse.move(left + dx, top + dy, { steps: 2 });
          await page.mouse.up();
          const after = await geom();
          const expected = { ...orig };
          const resize = a || b;
          expected[w] += (a * dx) / scale;
          expected[h] -= (b * dy) / scale;
          expected[keyX] += ((sx * dx) / scale) * (resize ? Math.abs(a) / 2 : 1);
          expected[keyY] -= ((sy * dy) / scale) * (resize ? Math.abs(b) / 2 : 1);
          tests++;
          if (!Object.keys(expected).every((k) => approx(expected[k], after[k])))
            failures.push([view, a, b, after, expected]);
          await key("Escape");
        }
    }
    await page.locator(".face-toggle").click();
    if (failures.length || errors.length) throw new Error(JSON.stringify({ failures, errors }));
    return { tests };
  } finally {
    if (viewport) await page.setViewportSize(viewport);
  }
}
