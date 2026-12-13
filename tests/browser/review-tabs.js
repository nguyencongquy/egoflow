async page => {
  // Fresh editable parking lot. All changes in this test are intercepted, including issue updates.
  const base = "**/api/scenes/sample-scene-0003";
  if (!page.url().endsWith("#/scenes/sample-scene-0003")) throw new Error("Use the parking lot");
  const original = page.viewportSize();
  const find = selector => page.locator(selector);
  const click = selector => find(selector).first().click({timeout: 4000});
  const check = (test, message) => { if (!test) throw new Error(message); };
  const errors = [];
  const report = err => errors.push(err.message);
  const waitForRows = () => find("#track-list .track-item").first().waitFor({timeout: 8000});
  const select = (panel, value) => find("#panel-" + panel + " .review-toolbar select").selectOption(value, {timeout: 4000});
  let applied;
  let issueStatus = "open";
  let preview;
  let revision;
  const fixture = async route => {
    const response = await route.fetch();
    const data = await response.json();
    revision = data.scene.revision;
    data.issues = [{
      issue_id: "test-issue", track_id: "car-slot-01", frame_index: 3, severity: "minor",
      issue_type: "heading", comment: "Kiểm tra hướng", status: issueStatus,
    }];
    await route.fulfill({response, json: data});
  };
  const intercept = async route => {
    const req = route.request();
    if (req.method() === "GET") return route.continue();
    const payload = req.postDataJSON();
    if (req.url().endsWith("/segments/batch-review")) {
      if (payload.preview) {
        preview = payload;
        return route.fulfill({ json: {
          revision, matched_segment_ids: ["car-slot-01:F0-F11"], affected_box_count: 12,
          affected_track_ids: ["car-slot-01"], blocked_untrusted_segments: [],
          preserved_keyframe_count: 0, skipped_needs_categorization_count: 0,
        }});
      }
      applied = payload;
      return route.fulfill({json: {affected_box_count: 12, affected_track_ids: ["car-slot-01"]}});
    }
    if (req.url().endsWith("/issues/test-issue") && req.method() === "PATCH") {
      issueStatus = payload.status;
      return route.fulfill({json: {}});
    }
    errors.push("Unexpected write " + req.url());
    return route.abort();
  };
  page.on("pageerror", report);
  await page.route(base, fixture);
  await page.route(base + "/**", intercept);
  try {
    await page.reload();
    await waitForRows();
    await find("#tab-tracks").press("ArrowRight");
    check(await find("#panel-classes").isVisible(), "Arrow navigation");
    const search = find("#panel-classes input");
    await search.fill("00unknown00");
    await click("#class-list .track-empty button");
    check(await search.inputValue() === "", "Clear empty search");
    await search.fill("VEHICLE.TRUCK");
    await click("#class-list button");
    check(await find("#draw-class").inputValue() === "vehicle.truck", "Drawing class");
    check(await find("#panel-tracks").isVisible(), "Return to tracks");
    await find("#class-filter-select").selectOption("vehicle.car");
    await find("#tab-tracks").press("End");
    await find("#tab-qa").press("ArrowLeft");
    const frame = find(".frame-navigator input");
    check(await frame.inputValue() === "0", "Tab navigation changed frame");
    await select("segments", "pending");
    check(await find("#segment-list li").count() === 5, "Pending segments");
    await click("#reid-section summary");
    await click("#reid-list .review-jump");
    check(await find("#class-filter-select").inputValue() === "vehicle.car", "Preserve compatible class");
    await click("#reid-section summary");
    await click("#segment-list .review-jump");
    await find("#insp-track-id").filter({hasText: "Pedestrian"}).waitFor({timeout: 5000});
    check(await frame.inputValue() === "5", "Suggested frame");
    check(await find("#class-filter-select").inputValue() === "all", "Reveal hidden review target");
    await click("#panel-segments .review-toolbar button");
    const apply = find("#btn-batch-apply");
    const risk = find("#batch-filter-max-risk");
    check(await apply.isDisabled(), "No unpreviewed apply");
    await risk.fill("1.5");
    check(await find("#btn-batch-preview").isDisabled(), "Invalid risk");
    await risk.fill("0.45");
    await click("#btn-batch-preview");
    await find("#batch-preview-box strong").waitFor({timeout: 4000});
    check(await apply.isEnabled(), "Reviewable preview");
    await find("#batch-filter-class").selectOption("vehicle.car");
    check(await apply.isDisabled(), "New class invalidates preview");
    await click("#btn-batch-preview");
    await find("#batch-preview-box strong").waitFor({timeout: 4000});
    await risk.fill("0.50");
    check(await apply.isDisabled(), "New threshold invalidates preview");
    await click("#btn-batch-preview");
    await click("#btn-batch-apply");
    check(applied && applied.base_revision === revision && applied.segment_ids[0] === "car-slot-01:F0-F11" &&
      preview.class_names[0] === "vehicle.car" && applied.max_risk_score === 0.5, "Apply only previewed scope");
    await click("#panel-segments .review-toolbar button");
    await click("#tab-qa");
    await click("#qa-issue-list .review-jump");
    await find("#insp-track-id").filter({hasText: "Car #2"}).waitFor({timeout: 5000});
    check(await frame.inputValue() === "3", "Reported frame");
    await select("qa", "issues");
    await click("#qa-issue-list .btn:last-child");
    await find("#qa-issue-list button").filter({hasText: "Mở lại"}).waitFor({timeout: 5000});
    check(issueStatus === "resolved", "Resolve");
    await click("#qa-issue-list .btn");
    await find("#qa-issue-list button").filter({hasText: "Bỏ qua"}).waitFor({timeout: 5000});
    check(issueStatus === "open", "Reopen");
    await select("qa", "groups");
    await click("#research-review-list .review-jump");
    await select("qa", "auto");
    await click("#qc-warning-list summary");
    check(await find("#qc-warning-list details[open]").isVisible(), "Technical details");
    await click("#qc-warning-list .review-jump");
    await find("#insp-track-id").filter({hasText: "Barrier"}).waitFor({timeout: 5000});
    check(await frame.inputValue() === "0", "QC frame");
    await select("qa", "important");
    check(await find("#qc-warning-list li").count() === 5, "Severity filter");
    const qc = page.waitForResponse(r => r.url().includes("/qc?check_points=1"), {timeout: 8000});
    await click("#btn-run-qc-points");
    check((await qc).ok(), "Point check");
    for (const [width, height, theme, rail] of [[1440,900,"light",336],[1024,700,"dark",245]]) {
      await page.setViewportSize({width, height});
      await find("body").evaluate((el, value) => {el.dataset.theme = value;}, theme);
      await find(".studio-workspace").evaluate((el, px) => el.style.setProperty("--right", px+"px"), rail);
      for (const tab of ["classes", "segments", "qa"]) {
        await click("#tab-" + tab);
        const layout = await find("#panel-" + tab).evaluate(panel => {
          const body = panel.querySelector(".review-body, #class-list");
          const bottom = panel.getBoundingClientRect().bottom;
          return body.clientHeight > 0 && body.scrollWidth <= body.clientWidth + 1 &&
            body.getBoundingClientRect().bottom <= bottom + 1 && panel.scrollWidth <= panel.clientWidth + 1;
        });
        check(layout, theme + " overflow " + tab);
      }
    }
    check(!errors.length, JSON.stringify(errors));
    return {classes: true, segments: true, qc: true, widths: [336,245], errors};
  } finally {
    page.off("pageerror", report);
    await page.unroute(base, fixture);
    await page.unroute(base + "/**", intercept);
    if (original) await page.setViewportSize(original);
    await page.reload();
  }
}
