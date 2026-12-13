import { useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { api } from "./api";
import { appState, setTaxonomy, showToast, updatePrefs } from "./state.js";
import { StudioController } from "./studio.js";
import { WorkspaceTheme } from "./workspace";
import { StudioHeader } from "./StudioHeader";
import { Editor } from "./Editor";
import { EditorDialogs } from "./EditorDialogs";
import { SceneQueue } from "./SceneQueue";
import { ToastRegion } from "./ToastRegion";

export function StudioApp() {
  const controller = useRef<StudioController | null>(null);
  const [editing, setEditing] = useState(false);
  const [role, setRole] = useState<string>(appState.role);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const lifecycle = new AbortController();
    const { signal } = lifecycle;
    let activeHash = "";

    async function start() {
      try {
        const taxonomy = await api.getTaxonomy();
        if (signal.aborted) return;
        setTaxonomy(taxonomy);
      } catch (error) {
        if (signal.aborted) return;
        showToast(error instanceof Error ? error.message : String(error), "error");
      }

      // The controller needs the mounted canvases, including when opening a scene URL directly.
      const studio = new StudioController(signal);
      controller.current = studio;
      function navigate() {
        const hash = location.hash || "#/";
        if (hash === activeHash) return;
        if (activeHash.startsWith("#/scenes/") && !studio.allowNavigation()) {
          history.replaceState(null, "", activeHash);
          return;
        }
        activeHash = hash;
        const scene = hash.match(/^#\/scenes\/([^/?#]+)/);
        document.body.dataset.route = scene ? "studio" : "queue";
        flushSync(() => {
          setReady(true);
          setEditing(Boolean(scene));
        });
        if (scene) void studio.enter(decodeURIComponent(scene[1]));
        else studio.leave();
      }
      window.addEventListener("hashchange", navigate, { signal });
      navigate();
    }
    void start();
    return () => {
      lifecycle.abort();
      controller.current?.leave();
      controller.current = null;
    };
  }, []);

  function changeRole(next: string) {
    const studio = controller.current;
    if (editing && studio && !studio.allowNavigation()) return false;
    updatePrefs({ role: next });
    setRole(next);
    if (editing && studio) void studio.reloadAll();
    return true;
  }

  return (
    <WorkspaceTheme>
      <ToastRegion editing={editing} />
      <StudioHeader active={editing} onRole={changeRole} />
      <SceneQueue active={ready && !editing} role={role} />
      <Editor active={editing} />
      <EditorDialogs />
    </WorkspaceTheme>
  );
}
