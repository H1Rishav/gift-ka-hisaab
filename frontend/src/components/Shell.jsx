import Icon from "../art/NavIcons.jsx";
import { signOut } from "../lib/auth.js";
import { go } from "../lib/hooks.js";

const NAV = [
  { path: "/app", icon: "pile", label: "Gift pile", short: "Pile" },
  { path: "/app/add", icon: "add", label: "Gift add karo", short: "Add" },
  { path: "/app/calendar", icon: "calendar", label: "Calendar", short: "Calendar" },
  { path: "/app/didi", icon: "didi", label: "Hisaab Didi", short: "Didi" },
  { path: "/app/ghar", icon: "ghar", label: "Ghar & family", short: "Ghar" },
];

function active(route, path) {
  if (path === "/app") return route === "/app" || route.startsWith("/app/gift");
  if (path === "/app/calendar") return route.startsWith("/app/calendar") || route.startsWith("/app/event");
  return route.startsWith(path);
}

export function Logo({ small = false }) {
  return (
    <a href="#/" className={`logo ${small ? "logo-small" : ""}`} aria-label="Gift ka Hisaab home">
      <svg viewBox="0 0 64 64" width={small ? 28 : 34} height={small ? 28 : 34} aria-hidden="true">
        <rect x="8" y="22" width="48" height="36" rx="6" fill="#C2185B" />
        <rect x="4" y="14" width="56" height="12" rx="4" fill="#17261F" />
        <rect x="28" y="14" width="8" height="44" fill="#F2B705" />
        <path d="M32 14c-6-10-18-8-14-1 3 4 10 3 14 1zm0 0c6-10 18-8 14-1-3 4-10 3-14 1z" fill="#F2B705" />
      </svg>
      <span>
        Gift ka <b>Hisaab</b>
      </span>
    </a>
  );
}

export default function Shell({ route, email, children }) {
  return (
    <div className="shell">
      <aside className="sidebar">
        <Logo />
        <nav aria-label="Main">
          {NAV.map((n) => (
            <a key={n.path} href={`#${n.path}`} className={`nav-item ${active(route, n.path) ? "on" : ""}`} aria-current={active(route, n.path) ? "page" : undefined}>
              <Icon name={n.icon} /> {n.label}
            </a>
          ))}
        </nav>
        <div className="sidebar-foot">
          <span className="hint" title={email}>
            {email}
          </span>
          <button
            type="button"
            className="link-btn"
            onClick={() => {
              signOut();
              go("/login");
            }}
          >
            <Icon name="logout" size={18} /> Sign out
          </button>
        </div>
      </aside>
      <header className="topbar">
        <Logo small />
        <button
          type="button"
          className="link-btn"
          onClick={() => {
            signOut();
            go("/login");
          }}
        >
          Sign out
        </button>
      </header>
      <main className="content">{children}</main>
      <nav className="tabbar" aria-label="Main">
        {NAV.map((n) => (
          <a key={n.path} href={`#${n.path}`} className={`tab ${active(route, n.path) ? "on" : ""} ${n.icon === "add" ? "tab-add" : ""}`}>
            <Icon name={n.icon} size={n.icon === "add" ? 28 : 22} />
            <span>{n.short}</span>
          </a>
        ))}
      </nav>
    </div>
  );
}
