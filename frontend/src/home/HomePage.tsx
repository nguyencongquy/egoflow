import { useEffect } from "react";
import { HomeHeader } from "./HomeHeader";
import { Hero } from "./Hero";
import { ResearchStory } from "./ResearchStory";
import { initEditorialChapterReveal } from "./vf9_editorial_v4.js";

export function HomePage() {
  useEffect(() => {
    const reveal = initEditorialChapterReveal();
    const target = document.getElementById(location.hash.slice(1));
    if (target) {
      void document.fonts.ready.then(() => {
        if (target.isConnected && location.hash.slice(1) === target.id) target.scrollIntoView();
      });
    }
    return () => reveal?.destroy();
  }, []);
  return (
    <>
      <a href="#home-main" className="skip-link visually-hidden">
        Đến nội dung chính
      </a>
      <section
        id="project-home"
        className="project-home vf9-experience"
        lang="vi"
        data-hero-variant="v4"
        aria-labelledby="home-hero-title"
      >
        <HomeHeader />
        <main id="home-main" className="home-container vf9-home-main" tabIndex={-1}>
          <Hero />
          <ResearchStory />
        </main>
        <footer className="story-footer">
          EgoFlow · G05 <a href="/home/CREDITS.txt">Nguồn và ghi công hình ảnh</a>{" "}
          <a href="/home/assets/vf9/ASSET_MANIFEST_V4.json">Mô hình VF 9</a>{" "}
          <a href="/home/assets/street/STREET_ASSET_MANIFEST.json">Bề mặt đường phố</a>
        </footer>
      </section>
    </>
  );
}
