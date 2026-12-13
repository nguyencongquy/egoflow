import { Logo } from "../Logo";

export function HomeHeader() {
  return (
    <header id="home-topbar" className="home-topbar">
      <div className="home-topbar-inner">
        <a id="nav-home" className="home-brand" href="/" aria-current="page">
          <Logo />
        </a>
        <nav className="home-nav" aria-label="Điều hướng chính">
          <a className="home-nav-link" href="#chapter-data">
            Kết quả
          </a>
          <a className="home-nav-link" href="/dashboard.html">Benchmark LiDAR</a>
        </nav>
      </div>
    </header>
  );
}
