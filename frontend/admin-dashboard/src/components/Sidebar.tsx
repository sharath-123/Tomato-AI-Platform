
import {
  Activity,
  Layers3,
  Zap,
} from "lucide-react";

export type DashboardPage = "overview" | "analytics" | "providers";

interface SidebarProps {
  activePage: DashboardPage;
  onNavigate: (page: DashboardPage) => void;
}

const navigation = [
  { id: "overview" as const, label: "Overview", icon: Activity },
  { id: "analytics" as const, label: "Analytics", icon: Layers3 },
  { id: "providers" as const, label: "Providers", icon: Zap },
];

export default function Sidebar({
  activePage,
  onNavigate,
}: SidebarProps) {
  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-mark">T</div>
        <div>
          <strong>tomato</strong>
          <span>AI PLATFORM</span>
        </div>
      </div>

      <div className="nav-label">PLATFORM</div>

      <nav className="sidebar-navigation">
        {navigation.map((item) => {
          const Icon = item.icon;

          return (
            <button
              key={item.id}
              type="button"
              className={`nav-item ${
                activePage === item.id ? "active" : ""
              }`}
              onClick={() => onNavigate(item.id)}
              aria-current={
                activePage === item.id ? "page" : undefined
              }
            >
              <Icon size={18} />
              {item.label}
            </button>
          );
        })}
      </nav>

      <div className="sidebar-bottom">
        <div className="status-dot" />
        Platform monitoring
        <span>Local</span>
      </div>
    </aside>
  );
}
