import { createRoot } from "react-dom/client";
import { HomePage } from "./HomePage";
import "./home.css";
import "./vf9_hero.css";
import "./vf9_editorial_v4.css";
import "./light.css";
import "./story.css";

if (location.hash.startsWith("#/")) {
  location.replace("/studio.html" + location.search + location.hash);
} else {
  Object.assign(document.body.dataset, { route: "home", heroVariant: "v4", staticHero: "true" });
  createRoot(document.getElementById("root")!).render(<HomePage />);
}
