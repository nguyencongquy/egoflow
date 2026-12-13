async page => {
  // Use an isolated, editable parking-lot scene. Only the browser sees the extra statuses.
  if (!page.url().endsWith("#/scenes/sample-scene-0003")) throw new Error("Open the sample parking lot");
  const find = selector => page.locator(selector);
  const check = (ok, message) => { if (!ok) throw new Error(message); };
  const wait = fn => page.waitForFunction(fn, null, {timeout: 4000});
  const viewport = page.viewportSize();
  check(!await find("#btn-cancel-draft").isVisible(), "Unfinished edit");
  const api="**/api/scenes/sample-scene-0003";
  const mock = async route => {
    const response = await route.fetch();
    const data = await response.json();
    const absence = {track_id: "car-slot-01", start_frame: 3, end_frame: 3, reason: "deleted_box"};
    data.absence_intervals.push(absence);
    data.tracks.find(t => t.track_id === absence.track_id).absence_intervals = [absence];
    data.tracks.find(t => t.track_id === "car-slot-02").review_state = "reviewed_accepted";
    await route.fulfill({response, json: data});
  };
  await page.route(api, mock);
  try {
    await page.setViewportSize({width: 1024, height: 700});
    await page.reload();
    await find(".track-flag.absent").waitFor({timeout: 5000});
    await page.evaluate(() => document.querySelector(".studio-workspace").style.setProperty("--right", "245px"));
    await page.evaluate(() => document.fonts.ready.then(() => true));
    const car = find(".track-item").nth(1);
    check(await car.locator(".coarse").isVisible() && await car.locator(".absent").innerText() === "Vắng 1", "Missing status");
    check(await find(".track-flag.accepted").isVisible(), "Review status");
    check(await find(".track-summary").evaluateAll(rows => rows.every(row => row.scrollWidth <= row.clientWidth)), "Narrow list overflow");
    check(!await find(".section-yaw:visible").count(), "No angles without selection");
    await car.click();
    await wait(() => document.querySelectorAll(".section-yaw").length === 3 &&
      [...document.querySelectorAll(".section-yaw")].every(el => el.textContent === "90.0°"));
    for (const id of ["top", "front", "side"]) {
      const box = await find("#pane-" + id + " canvas").boundingBox();
      const x = box.x + box.width / 2, y = box.y + box.height / 2;
      await page.mouse.move(x, y);
      await page.keyboard.down("Shift");
      await page.mouse.down();
      try {
        await page.mouse.move(x - box.width / 5, y, {steps: 3});
        await wait(() => {
          const labels = [...document.querySelectorAll(".section-yaw")];
          return parseFloat(labels[0].textContent) > 150 && labels.every(el =>
            el.textContent === labels[0].textContent && el.clientWidth > 0 && el.scrollWidth <= el.clientWidth);
        });
      } finally {
        await page.keyboard.press("Escape");
        await page.mouse.up();
        await page.keyboard.up("Shift");
      }
      await wait(() => [...document.querySelectorAll(".section-yaw")].every(el => el.textContent === "90.0°"));
    }
    await find("#workspace-toolbar button[title='Xem phím tắt']").click();
    const help = find("#dialog-shortcuts .shortcut-group").first();
    for (const key of ["A", "D", "←", "→"])
      check(await help.getByText(key, {exact: true}).isVisible(), "Shortcut " + key);
    await page.keyboard.press("Escape");
    await page.keyboard.press("d");
    await wait(() => document.querySelectorAll(".frame-cell")[1].matches(".is-active"));
    await page.keyboard.press("a");
    await wait(() => document.querySelectorAll(".frame-cell")[0].matches(".is-active"));
    await find(".frame-cell").nth(3).click();
    await find(".frame-cell.is-active.is-absent .frame-outside").waitFor({timeout: 4000});
    for (const [width, theme] of [[1024, "light"], [820, "dark"], [1440, "light"]]) {
      await page.setViewportSize({width, height: 720});
      await page.evaluate(theme => {
        document.body.dataset.theme = theme;
        dispatchEvent(new CustomEvent("egoflow-toast", {detail: {message: "Đã cập nhật trạng thái vật thể", kind: "ok"}}));
      }, theme);
      await find("#workspace-grid .toast").last().waitFor({timeout: 3000});
      check(await find(".frame-cell.is-active").evaluate(cell => {
        const style = getComputedStyle(cell);
        return style.backgroundImage.includes("repeating-linear-gradient") && style.boxShadow !== "none";
      }), "Active absence stripes " + theme);
      check(await find(".toast").evaluateAll(items => {
        const sidebar = document.querySelector("#workspace-sidebar").getBoundingClientRect();
        return items.every(el => el.getBoundingClientRect().right <= sidebar.left &&
          getComputedStyle(el).pointerEvents === "none");
      }), "Toast overlaps sidebar at " + width);
    }
    check(!await find("#btn-cancel-draft").isVisible(), "Rotation left a draft");
    return {rotations: 3, themes: 2, statuses: 3, shortcuts: 4, toastWidths: 3};
  } finally {
    await page.unroute(api, mock);
    if (viewport) await page.setViewportSize(viewport);
    await page.reload();
  }
}
