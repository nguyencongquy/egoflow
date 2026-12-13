import type { FormEvent } from "react";
import { api } from "./api";
import { showToast } from "./state.js";
import type { Scene } from "./api";

type ImportProps = { scenes: Scene[]; onImported: () => void };

export function ImportDialogs({ scenes, onImported }: ImportProps) {
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const input = (id: string) =>
      form.querySelector<HTMLInputElement | HTMLSelectElement>(`#${id}`)!.value.trim();
    try {
      if (form.id === "form-ingest") {
        const dataroot = input("ingest-dataroot");
        if (!dataroot) return;
        const res = await api.ingestNuScenes({
          dataroot,
          version: input("ingest-version") || "v1.0-mini",
          batch_name: input("ingest-batch-name") || null,
        });
        showToast(`Ingested ${res.ingested.length} scene(s), skipped ${res.skipped.length}.`, "ok");
      } else {
        const file = form.querySelector<HTMLInputElement>("#prelabels-file")?.files?.[0];
        if (!file) return;
        const res = await api.importPrelabels(input("prelabels-scene") || null, {
          prelabels: JSON.parse(await file.text()),
          mode: input("prelabels-mode") || "merge",
          min_score: Number(input("prelabels-min-score") || "0"),
        });
        showToast(`Imported ${res.imported} pre-label box(es).`, "ok");
      }
      form.closest("dialog")?.close();
      onImported();
    } catch (error) {
      showToast(error instanceof Error ? error.message : String(error), "error");
    }
  }
  return (
    <>
      <dialog
        onClick={(event) => {
          if (event.target === event.currentTarget) event.currentTarget.close();
        }}
        id="dialog-ingest"
        className="modal"
      >
        <form onSubmit={submit} id="form-ingest" method="dialog" className="modal-body">
          <div className="modal-head">
            <h2>Open nuScenes dataset</h2>
            <button
              type="button"
              className="btn btn-xs btn-ghost"
              onClick={(event) => event.currentTarget.closest("dialog")?.close()}
              data-close-dialog
            >
              Close
            </button>
          </div>
          <label className="field-stack">
            <span>Path on the Studio host containing samples/ and v1.0-mini/scene.json</span>
            <input
              id="ingest-dataroot"
              type="text"
              className="input-compact"
              placeholder="data/nuscenes-mini"
              required
            />
          </label>
          <div className="field-grid-2">
            <label className="field-stack">
              <span>Version</span>
              <input
                id="ingest-version"
                type="text"
                className="input-compact"
                defaultValue="v1.0-mini"
                required
              />
            </label>
            <label className="field-stack">
              <span>Batch name (optional)</span>
              <input id="ingest-batch-name" type="text" className="input-compact" placeholder="Drive batch" />
            </label>
          </div>
          <div className="modal-actions">
            <button
              type="button"
              className="btn btn-sm"
              onClick={(event) => event.currentTarget.closest("dialog")?.close()}
              data-close-dialog
            >
              Cancel
            </button>
            <button type="submit" className="btn btn-sm btn-primary">
              Load scenes
            </button>
          </div>
        </form>
      </dialog>

      <dialog
        onClick={(event) => {
          if (event.target === event.currentTarget) event.currentTarget.close();
        }}
        id="dialog-prelabels"
        className="modal"
      >
        <form onSubmit={submit} id="form-prelabels" method="dialog" className="modal-body">
          <div className="modal-head">
            <h2>Import predictions</h2>
            <button
              type="button"
              className="btn btn-xs btn-ghost"
              onClick={(event) => event.currentTarget.closest("dialog")?.close()}
              data-close-dialog
            >
              Close
            </button>
          </div>
          <label className="field-stack">
            <span>
              Choose a JSON file with predictions by scene and frame. Import images and ZIP files when loading the dataset.
            </span>
            <input id="prelabels-file" type="file" accept=".json,application/json" required />
          </label>
          <div className="field-grid-2">
            <label className="field-stack">
              <span>Target scene (optional for batch JSON)</span>
              <select id="prelabels-scene" className="select-compact">
                <option value="">Auto-match from JSON</option>
                {scenes.map((scene) => (
                  <option key={scene.scene_token} value={scene.scene_token}>
                    {scene.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="field-stack">
              <span>Import mode</span>
              <select id="prelabels-mode" className="select-compact">
                <option value="merge">Merge (keep human edits)</option>
                <option value="replace_prelabels">Replace unreviewed pre-labels</option>
                <option value="replace_all">Replace all boxes</option>
              </select>
            </label>
          </div>
          <label className="field-stack">
            <span>Minimum score threshold</span>
            <input
              id="prelabels-min-score"
              type="number"
              step="0.05"
              min="0"
              max="1"
              defaultValue="0.0"
              className="input-compact tabular"
            />
          </label>
          <div className="modal-actions">
            <button
              type="button"
              className="btn btn-sm"
              onClick={(event) => event.currentTarget.closest("dialog")?.close()}
              data-close-dialog
            >
              Cancel
            </button>
            <button type="submit" className="btn btn-sm btn-primary">
              Import labels
            </button>
          </div>
        </form>
      </dialog>
    </>
  );
}
