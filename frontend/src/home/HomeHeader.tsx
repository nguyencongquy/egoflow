import { Logo } from "../Logo";

export function HomeHeader() {
  return (
    <header id="home-topbar" className="home-topbar">
      <div className="home-topbar-inner">
        <a id="nav-home" className="home-brand" href="/" aria-current="page">
          <Logo />
        </a>
        <a className="edition-owner" href="https://github.com/nguyencongquy">Nguyen Cong Quy</a>
        <nav className="home-nav" aria-label="Main navigation">
          <a className="home-nav-link" href="#chapter-data">
            Results
          </a>
          <a className="home-nav-link" href="/dashboard.html">Benchmark</a>
          <a id="nav-workspace" className="home-nav-link" href="/studio.html#/">Open Studio</a>
        </nav>
      </div>
    </header>
  );
}
