
import { useState } from "react";
import {
  Activity,
  Coins,
  Gauge,
  RefreshCw,
  ShieldCheck,
  Zap,
  Layers3,
  LayoutDashboard,
  ChartNoAxesCombined,
  Server,
} from "lucide-react";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { fetchMetrics } from "./services/metrics";
import type { DashboardMetrics } from "./types/metrics";
import "./App.css";

export type DashboardPage = "overview" | "analytics" | "providers";

interface SidebarProps {
  activePage: DashboardPage;
  onNavigate: (page: DashboardPage) => void;
}

function Sidebar({ activePage, onNavigate }: SidebarProps) {
  const navItems = [
    { page: "overview" as const, label: "Overview", icon: LayoutDashboard },
    { page: "analytics" as const, label: "Analytics", icon: ChartNoAxesCombined },
    { page: "providers" as const, label: "Providers", icon: Server },
  ];

  return (
    <aside className="sidebar">
      <div className="brand">Tomato AI</div>
      <nav>
        {navItems.map(({ page, label, icon: Icon }) => (
          <button
            key={page}
            className={activePage === page ? "active" : ""}
            onClick={() => onNavigate(page)}
            type="button"
          >
            <Icon size={18} />
            <span>{label}</span>
          </button>
        ))}
      </nav>
    </aside>
  );
}

function App() {
  const [adminKey, setAdminKey] = useState("");
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [days, setDays] = useState(7);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [activePage, setActivePage] =
    useState<DashboardPage>("overview");

  async function loadMetrics(key = adminKey, period = days) {
    if (!key.trim()) {
      setError("Enter your admin API key to continue.");
      return;
    }

    setLoading(true);
    setError("");

    try {
      const data = await fetchMetrics(key, period);
      setMetrics(data);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load metrics."
      );
    } finally {
      setLoading(false);
    }
  }

  const cards = metrics
    ? [
        {
          label: "Total requests",
          value: metrics.total_requests.toLocaleString(),
          icon: Activity,
        },
        {
          label: "Total spend",
          value: `₹${metrics.total_spend_inr.toFixed(6)}`,
          icon: Coins,
        },
        {
          label: "Error rate",
          value: `${metrics.error_rate_percent}%`,
          icon: ShieldCheck,
        },
        {
          label: "P95 latency",
          value:
            metrics.p95_latency_ms === null
              ? "—"
              : `${metrics.p95_latency_ms.toFixed(0)} ms`,
          icon: Gauge,
        },
      ]
    : [];

  const pageInfo = {
    overview: {
      eyebrow: "CONTROL PLANE / OVERVIEW",
      title: "Platform overview",
      description: "Monitor your LLM infrastructure and usage.",
    },
    analytics: {
      eyebrow: "CONTROL PLANE / ANALYTICS",
      title: "Platform analytics",
      description: "Review platform performance, usage and spending.",
    },
    providers: {
      eyebrow: "CONTROL PLANE / PROVIDERS",
      title: "Provider management",
      description: "Monitor provider requests and usage statistics.",
    },
  };

  const currentPage = pageInfo[activePage];

  function renderOverview() {
    if (!metrics) return null;

    return (
      <>
        <section className="overview-heading">
          <div>
            <h2>Performance snapshot</h2>
            <p>Live data from your Tomato PostgreSQL trace store.</p>
          </div>

          <span className="live-label">
            <span className="status-dot" /> Connected
          </span>
        </section>

        <section className="metric-grid">
          {cards.map((card) => {
            const Icon = card.icon;

            return (
              <article className="metric-card" key={card.label}>
                <div className="metric-top">
                  <span>{card.label}</span>
                  <Icon size={19} />
                </div>

                <strong>{card.value}</strong>
                <small>Last {metrics.period_days} days</small>
              </article>
            );
          })}
        </section>

        <section className="detail-grid">
          <article className="panel provider-panel">
            <div className="panel-heading">
              <div>
                <h2>Provider usage</h2>
                <p>Requests by model provider</p>
              </div>
            </div>

            {metrics.providers.length ? (
              <ResponsiveContainer width="100%" height={270}>
                <BarChart data={metrics.providers}>
                  <CartesianGrid
                    strokeDasharray="3 3"
                    vertical={false}
                    stroke="#e9e9ee"
                  />
                  <XAxis dataKey="provider" />
                  <YAxis allowDecimals={false} />
                  <Tooltip />
                  <Bar
                    dataKey="requests"
                    fill="#e05252"
                    radius={[5, 5, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <p className="empty-state">No provider data yet.</p>
            )}
          </article>

          <article className="panel">
            <div className="panel-heading">
              <div>
                <h2>Usage summary</h2>
                <p>Token and cache statistics</p>
              </div>
            </div>

            <div className="summary-row">
              <span>Prompt tokens</span>
              <strong>{metrics.prompt_tokens.toLocaleString()}</strong>
            </div>

            <div className="summary-row">
              <span>Completion tokens</span>
              <strong>{metrics.completion_tokens.toLocaleString()}</strong>
            </div>

            <div className="summary-row">
              <span>Total tokens</span>
              <strong>{metrics.total_tokens.toLocaleString()}</strong>
            </div>

            <div className="summary-row">
              <span>Cache hits</span>
              <strong>{metrics.cache_hits}</strong>
            </div>

            <div className="summary-row">
              <span>Cache hit rate</span>
              <strong>{metrics.cache_hit_rate_percent}%</strong>
            </div>

            <div className="summary-row">
              <span>P50 latency</span>
              <strong>
                {metrics.p50_latency_ms?.toFixed(2) ?? "—"} ms
              </strong>
            </div>
          </article>
        </section>

        <section className="panel team-panel">
          <div className="panel-heading">
            <div>
              <h2>Team usage</h2>
              <p>Requests and spend across teams</p>
            </div>
          </div>

          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Team</th>
                  <th>Requests</th>
                  <th>Total spend</th>
                </tr>
              </thead>

              <tbody>
                {metrics.teams.map((team) => (
                  <tr key={team.team_id}>
                    <td>{team.team_name}</td>
                    <td>{team.requests}</td>
                    <td>₹{team.spend_inr.toFixed(6)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </>
    );
  }

  function renderAnalytics() {
    if (!metrics) return null;

    return (
      <>
        <section className="metric-grid">
          <article className="metric-card">
            <div className="metric-top">
              <span>Total tokens</span>
              <Layers3 size={19} />
            </div>
            <strong>{metrics.total_tokens.toLocaleString()}</strong>
            <small>Prompt + completion tokens</small>
          </article>

          <article className="metric-card">
            <div className="metric-top">
              <span>Cache hits</span>
              <Zap size={19} />
            </div>
            <strong>{metrics.cache_hits.toLocaleString()}</strong>
            <small>{metrics.cache_hit_rate_percent}% cache hit rate</small>
          </article>

          <article className="metric-card">
            <div className="metric-top">
              <span>P50 latency</span>
              <Gauge size={19} />
            </div>
            <strong>
              {metrics.p50_latency_ms?.toFixed(0) ?? "—"} ms
            </strong>
            <small>Median request latency</small>
          </article>

          <article className="metric-card">
            <div className="metric-top">
              <span>P95 latency</span>
              <Activity size={19} />
            </div>
            <strong>
              {metrics.p95_latency_ms?.toFixed(0) ?? "—"} ms
            </strong>
            <small>95th percentile latency</small>
          </article>
        </section>

        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Provider performance</h2>
              <p>Request distribution across providers</p>
            </div>
          </div>

          {metrics.providers.length ? (
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={metrics.providers}>
                <CartesianGrid
                  strokeDasharray="3 3"
                  vertical={false}
                  stroke="#e9e9ee"
                />
                <XAxis dataKey="provider" />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar
                  dataKey="requests"
                  fill="#e05252"
                  radius={[5, 5, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <p className="empty-state">No analytics data available.</p>
          )}
        </section>

        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Token consumption</h2>
              <p>Token usage during the selected period</p>
            </div>
          </div>

          <div className="summary-row">
            <span>Prompt tokens</span>
            <strong>{metrics.prompt_tokens.toLocaleString()}</strong>
          </div>

          <div className="summary-row">
            <span>Completion tokens</span>
            <strong>{metrics.completion_tokens.toLocaleString()}</strong>
          </div>

          <div className="summary-row">
            <span>Total tokens</span>
            <strong>{metrics.total_tokens.toLocaleString()}</strong>
          </div>
        </section>
      </>
    );
  }

  function renderProviders() {
    if (!metrics) return null;

    return (
      <section className="panel team-panel">
        <div className="panel-heading">
          <div>
            <h2>Provider statistics</h2>
            <p>Requests, errors and spend by provider</p>
          </div>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Provider</th>
                <th>Requests</th>
                <th>Errors</th>
                <th>Total spend</th>
              </tr>
            </thead>

            <tbody>
              {metrics.providers.map((provider) => (
                <tr key={provider.provider}>
                  <td>{provider.provider}</td>
                  <td>{provider.requests}</td>
                  <td>—</td>
                  <td>₹{provider.spend_inr.toFixed(6)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {!metrics.providers.length && (
          <p className="empty-state">No provider data available.</p>
        )}
      </section>
    );
  }

  return (
    <div className="app-shell">
      <Sidebar
        activePage={activePage}
        onNavigate={setActivePage}
      />

      <main className="main-content">
        <header className="topbar">
          <div>
            <div className="eyebrow">{currentPage.eyebrow}</div>
            <h1>{currentPage.title}</h1>
            <p>{currentPage.description}</p>
          </div>

          <div className="top-actions">
            <select
              value={days}
              onChange={(event) => {
                const period = Number(event.target.value);
                setDays(period);

                if (metrics && adminKey.trim()) {
                  loadMetrics(adminKey, period);
                }
              }}
            >
              <option value={1}>Last 24 hours</option>
              <option value={7}>Last 7 days</option>
              <option value={30}>Last 30 days</option>
              <option value={90}>Last 90 days</option>
            </select>

            <button
              className="refresh-button"
              onClick={() => loadMetrics()}
              disabled={loading}
            >
              <RefreshCw size={16} />
              {loading ? "Loading..." : "Refresh"}
            </button>
          </div>
        </header>

        {!metrics && (
          <section className="auth-panel">
            <h2>Connect to your platform</h2>
            <p>Enter your administrator API key to load live metrics.</p>

            <div className="key-form">
              <input
                type="password"
                value={adminKey}
                onChange={(event) => setAdminKey(event.target.value)}
                placeholder="Tomato admin API key"
                autoComplete="off"
              />

              <button
                onClick={() => loadMetrics()}
                disabled={loading}
              >
                {loading ? "Connecting..." : "Connect dashboard"}
              </button>
            </div>

            {error && <p className="error-message">{error}</p>}
          </section>
        )}

        {metrics && (
          <>
            {activePage === "overview" && renderOverview()}
            {activePage === "analytics" && renderAnalytics()}
            {activePage === "providers" && renderProviders()}
          </>
        )}

        {error && metrics && (
          <p className="error-message">{error}</p>
        )}

        <footer>
          Tomato AI Platform · Enterprise LLM observability
        </footer>
      </main>
    </div>
  );
}

export default App;
