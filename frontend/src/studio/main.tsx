import { createRoot } from "react-dom/client";
import { StudioApp } from "./StudioApp";
import { appState } from "./state.js";
import "./styles.css";
import "./workspace.css";
import "./controls.css";
import "./panes.css";
import "./sidebar.css";
import "./review.css";
import "./queue.css";
import "./dialogs.css";

Object.assign(document.body.dataset, { theme: appState.theme, route: "queue" });
createRoot(document.getElementById("root")!).render(<StudioApp />);
