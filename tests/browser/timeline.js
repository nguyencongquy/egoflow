async (page) => {
  // Run on a freshly opened sample scene. No workflow or annotation writes.
  const viewport = page.viewportSize()
  const toggle = page.locator("#btn-timeline-detail")
  const play = page.locator("#btn-play-toggle")
  const cells = page.locator(".frame-cell")
  const current = page.locator(".frame-cell.is-active")
  await cells.first().waitFor({ state: "visible" })
  if (await page.locator("#btn-cancel-draft").isVisible()) throw new Error("Unfinished draft")
  const initial = await current.getAttribute("aria-label")
  const expanded = await toggle.getAttribute("aria-expanded")
  const frame = (i) =>
    page.waitForFunction(
      (index) => document.querySelectorAll(".frame-cell")[index]?.classList.contains("is-active"),
      i,
      { timeout: 5000 },
    )
  const errors = []
  const sizes = [
    [1920, 938],
    [1440, 900],
    [1280, 720],
    [1024, 720],
    [820, 720],
  ]
  try {
    await page.evaluate(() => document.fonts.ready.then(() => true))
    for (const [width, height] of sizes) {
      await page.setViewportSize({ width, height })
      for (const state of ["true", "false"]) {
        if ((await toggle.getAttribute("aria-expanded")) !== state) await toggle.click()
        const problems = await page.locator(".timeline-dock").evaluate((dock) => {
          const failures = []
          const footer = dock.getBoundingClientRect()
          const sidebar = document.querySelector("#workspace-sidebar").getBoundingClientRect()
          if (sidebar.bottom > footer.top + 1 || footer.bottom > innerHeight + 1) failures.push("overlap")
          if (dock.scrollWidth > dock.clientWidth + 1) failures.push("page overflow")
          for (const el of dock.querySelectorAll(".timeline-controls, .timeline-strip, .frame-cell")) {
            if (el.clientHeight < 26 || el.scrollHeight > el.clientHeight + 1) failures.push(el.className)
          }
          if (dock.querySelector("#btn-timeline-detail").offsetWidth > 44) failures.push("stretched toggle")
          return failures
        })
        if (problems.length) errors.push({ width, state, problems })
      }
    }
    await cells.first().click()
    await frame(0)
    await page.locator("#btn-next-frame").click()
    await frame(1)
    await page.locator("#btn-prev-frame").click()
    await frame(0)
    await cells.nth(2).click()
    await frame(2)
    await page.keyboard.press("Space")
    await page.waitForFunction(
      () => !document.querySelectorAll(".frame-cell")[2]?.classList.contains("is-active"),
      null,
      { timeout: 5000 },
    )
    await play.click()
    await page.waitForTimeout(180)
    const paused = await current.getAttribute("aria-label")
    await page.waitForTimeout(450)
    if ((await current.getAttribute("aria-label")) !== paused) errors.push("pause failed")
    await cells.nth((await cells.count()) - 2).click()
    await frame((await cells.count()) - 2)
    await page.keyboard.press("ArrowRight")
    await frame((await cells.count()) - 1)
    if (
      !(await current.evaluate((cell) => {
        const bounds = cell.getBoundingClientRect(),
          row = cell.parentElement.getBoundingClientRect()
        return bounds.left >= row.left - 1 && bounds.right <= row.right + 1
      }))
    )
      errors.push("last frame not in view")
    if (errors.length) throw new Error(JSON.stringify(errors))
    return { layouts: sizes.length * 2, frames: await cells.count() }
  } finally {
    if ((await play.getAttribute("aria-label")) === "Tạm dừng") await play.click()
    if ((await toggle.getAttribute("aria-expanded")) !== expanded) await toggle.click()
    if (viewport) await page.setViewportSize(viewport)
    if (initial) await page.getByRole("button", { name: initial, exact: true }).click({ timeout: 3000 })
  }
}
