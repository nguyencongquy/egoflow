export function ResearchControls() {
  return (
    <details id="research-panel" className="research-panel" hidden>
      <summary>Research details</summary>
      <div id="research-summary"></div>
      <div id="research-anchors" className="research-anchor-buttons"></div>
      <a id="research-mode-link"></a>
      <div id="research-controls" hidden>
        <p className="research-note">
          Compare against reference labels. Results are recomputed for evaluation only.
        </p>
        <label>
          Algorithm <select id="research-method"></select>
        </label>
        <label>
          Anchor source{" "}
          <select id="research-input">
            <option value="seeded">Reference anchors</option>
            <option value="workspace">Saved anchors</option>
          </select>
        </label>
        <label hidden>
          <input id="research-outer" type="checkbox" /> <span id="research-outer-label"></span>
        </label>
        <button id="research-run" type="button" className="btn btn-sm btn-primary">
          Run comparison
        </button>
        <fieldset className="research-layers">
          <legend>Layers</legend>
          <label>
            <input type="checkbox" defaultValue="gt" /> <span data-layer="gt">Reference</span>
          </label>
          <label>
            <input type="checkbox" defaultValue="baseline" /> <span data-layer="baseline">Baseline</span>
          </label>
          <label>
            <input type="checkbox" defaultValue="prediction" defaultChecked />{" "}
            <span data-layer="prediction">Prediction</span>
          </label>
          <label>
            <input type="checkbox" defaultValue="anchor" defaultChecked /> <span data-layer="anchor">Anchor</span>
          </label>
          <label>
            <input type="checkbox" defaultValue="trajectory" /> Trajectory
          </label>
          <label>
            <input type="checkbox" defaultValue="error" /> Position error
          </label>
        </fieldset>
        <p id="research-result" role="status"></p>
        <button id="research-worst" type="button" className="btn btn-sm" hidden>
          Go to largest error
        </button>
        <p id="research-frame-report"></p>
        <button id="research-oracle" type="button" className="btn btn-xs">
          Find longest pair · retrospective
        </button>
        <p id="research-oracle-result" className="research-note" role="status"></p>
      </div>
    </details>
  );
}
