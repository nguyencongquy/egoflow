async page => {
  // Start on dashboard.html with the matching eight-case QC demo enabled.
  const original = page.viewportSize();
  const method = page.getByRole("combobox", { name: "Phép thử" });
  const task = page.getByRole("combobox", { name: "Kết quả theo tác vụ" });
  const cases = page.getByRole("group", { name: "Chọn ca" }).getByRole("button");
  const link = page.getByRole("link", { name: /Mở ca trong Studio/ });
  const rows = page.locator("tbody tr");
  try {
    await link.waitFor({ timeout: 5000 });
    for (const id of ["I", "L", "P", "T", "clean", "noise", "gross", "Inoise"]) {
      await method.selectOption(id);
      if (await page.locator(".bar strong").count() !== 2) throw Error("Missing comparison " + id);
    }
    await method.selectOption("L");
    await page.getByText(/V6 đạt 1\/71, V7 đạt 1\/71/).waitFor();
    for (let i = 0; i < 8; i++) {
      await cases.nth(i).click();
      const expected = "/studio.html#/scenes/research-0" + (i + 1) + "?mode=guide";
      if (await link.getAttribute("href") !== expected) throw Error("Wrong scene " + expected);
      for (const key of ["T", "P", "I"]) {
        await task.selectOption(key);
        if (await rows.count() === 0) throw Error("No results for " + expected + key);
      }
      if (i === 3 && await page.getByText("Thiếu tham chiếu").count() !== 2) throw Error("Missing references");
      if (i === 4 && (await rows.locator("th").allTextContents()).join() !== "F1,F9,F10,F11,F12") {
        throw Error("Outside interval crossed");
      }
    }
    for (const width of [1280, 768, 390, 320]) {
      await page.setViewportSize({ width, height: 820 });
      if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) {
        throw Error("Horizontal overflow at " + width);
      }
    }
    return "8 methods, 8 QC scenes, 3 tasks, 4 viewport widths";
  } finally {
    if (original) await page.setViewportSize(original);
  }
}
