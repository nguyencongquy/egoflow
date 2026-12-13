// Native dialogs keep the keyboard and focus inside Studio while a decision is pending.
export function confirmAction(title: string, message: string, action: string, danger = false) {
  const dialog = document.querySelector<HTMLDialogElement>("#dialog-confirm")!;
  if (dialog.open) return Promise.resolve(false);
  dialog.querySelector("#confirm-title")!.textContent = title;
  dialog.querySelector("#confirm-message")!.textContent = message;
  dialog.querySelector("#confirm-accept")!.textContent = action;
  dialog.dataset.danger = String(danger);
  dialog.returnValue = "";
  const route = location.hash;
  dialog.showModal();
  dialog.querySelector<HTMLButtonElement>(".modal-actions [data-close-dialog]")!.focus();
  return new Promise<boolean>(resolve => {
    dialog.addEventListener("close", () => {
      resolve(dialog.returnValue === "accept" && location.hash === route);
    }, { once: true });
  });
}

export function dialogFeedback(dialog: HTMLDialogElement, message = "", error = false) {
  const region = dialog.querySelector<HTMLElement>(".dialog-feedback")!;
  region.hidden = !message;
  region.textContent = message;
  region.dataset.error = String(error);
}

export function bindDialogs(signal: AbortSignal, stopPlayback: () => void) {
  for (const dialog of document.querySelectorAll<HTMLDialogElement>(".studio-dialog")) {
    dialog.addEventListener("beforetoggle", event => {
      if ((event as ToggleEvent).newState !== "open") return;
      stopPlayback();
      dialogFeedback(dialog);
      dialog.querySelector(".dialog-content")?.scrollTo(0, 0);
    }, { signal });
    dialog.addEventListener("input", () => dialogFeedback(dialog), { signal });
    dialog.addEventListener("close", () => {
      if (!dialog.open) dialogFeedback(dialog);
    }, { signal });
  }
  window.addEventListener("hashchange", () => {
    document.querySelectorAll<HTMLDialogElement>(".studio-dialog[open]").forEach(d => d.close());
    document.querySelectorAll<HTMLElement>("[popover]:popover-open").forEach(p => p.hidePopover());
  }, { signal });
}
