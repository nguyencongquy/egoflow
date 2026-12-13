async page => {
  // Run from studio.html#/ on the combined research demo.
  const cards = page.locator("#research-cards a");
  const mode = name => page.locator('[data-research-mode="' + name + '"]').click();
  const suite = name => page.getByRole("group", { name: "Demo set" }).getByRole("button", { name }).click();
  const checkCards = async (count, prefix) => {
    await cards.first().waitFor();
    const links = await cards.evaluateAll(nodes => nodes.map(a => a.hash));
    if (links.length !== count || !links.every(link => link.startsWith("#/scenes/" + prefix))) {
      throw Error("Unexpected demo links " + links);
    }
  };
  await suite("QC");
  await checkCards(8, "research-0");
  await mode("clean");
  await checkCards(2, "clean-");
  await mode("benchmark");
  await suite("Legacy");
  await checkCards(8, "research-legacy-");
  if (await cards.filter({ hasText: "Multi-Anchor" }).count() !== 2) throw Error("Missing outer frames");
  await cards.nth(2).click();
  const outer = page.locator("#research-outer");
  const result = page.locator("#research-result");
  const compare = async frames => {
    await page.locator("#research-run").click();
    await result.filter({ hasText: frames }).waitFor({ timeout: 10000 });
  };
  await outer.waitFor();
  if (await outer.isChecked()) throw Error("Unexpected outer anchors by default");
  await compare("2 anchors · F8, F23");
  await outer.check();
  await compare("4 anchors · F7, F8, F23, F24");
  await page.locator("#research-method").selectOption("linear");
  if (await outer.isVisible() || await outer.isChecked() || await result.textContent()) {
    throw Error("Stale comparison after method change");
  }
  await page.locator("#research-method").selectOption("c07_ma");
  await outer.check();
  await page.locator("#research-input").selectOption("workspace");
  if (await outer.isVisible() || await outer.isChecked()) throw Error("Reference leaked into workspace");
  await compare("2 anchors · F8, F23");
  return "8 QC, 8 Legacy, 2 clean scenes, 2 vs 4 reference anchors and workspace isolation";
}
