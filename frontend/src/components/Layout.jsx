import { useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { api } from "../api";
import { primaryRole, useAuth } from "../auth";
import { usePolling } from "../hooks";
import { useLang } from "../i18n";

const NAV = {
  duty_doctor: [["/doctor", "cases"], ["/doctor/new", "newCase"]],
  neurosurgeon: [["/specialist", "myRequests"]],
  receiving_hospital: [["/hospital", "incoming"]],
  district_coordinator: [["/coordinator", "Roster & escalation"]],
  admin: [["/coordinator", "Roster & escalation"]],
};

const ROLE_LABEL = {
  duty_doctor: "Duty doctor", neurosurgeon: "Neurosurgeon",
  receiving_hospital: "Receiving hospital",
  district_coordinator: "District coordinator", admin: "Admin",
};

function Notifications() {
  const [open, setOpen] = useState(false);
  const { data, reload } = usePolling(
    () => api.get("/notifications").then((r) => r.data), 5000);
  const items = data || [];
  const unread = items.filter((n) => !n.is_read);

  const markRead = async (n) => {
    if (!n.is_read) await api.post(`/notifications/${n.id}/read`).catch(() => {});
    reload();
  };

  return (
    <div className="notif">
      <button className="ghost" onClick={() => setOpen(!open)}
              aria-label={`${unread.length} unread alerts`}>
        Alerts{unread.length > 0 && <span className="count">{unread.length}</span>}
      </button>
      {open && (
        <div className="notif-panel" role="dialog">
          {items.length === 0 && <p className="muted">No alerts yet.</p>}
          {items.slice(0, 15).map((n) => (
            <button key={n.id} className={`notif-item ${n.is_read ? "" : "unread"}`}
                    onClick={() => markRead(n)}>
              <strong>{n.title}</strong>
              <span>{n.message.split("\n")[0]}</span>
              <small>{new Date(n.created_at).toLocaleTimeString()}</small>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export default function Layout() {
  const { user, logout } = useAuth();
  const { t, lang, toggle } = useLang();
  const navigate = useNavigate();
  const role = primaryRole(user);

  return (
    <div className="app">
      <header className="topbar">
        <Link to="/" className="brand">Refer<span>or</span>Retain</Link>
        <nav>
          {(NAV[role] || []).map(([to, key]) => (
            <NavLink key={to} to={to} end>{t(key)}</NavLink>
          ))}
        </nav>
        <div className="top-actions">
          <Notifications />
          <button className="ghost" onClick={toggle}>{lang === "en" ? "தமிழ்" : "English"}</button>
          <button className="ghost" onClick={() => { logout(); navigate("/login"); }}>
            {t("signOut")}
          </button>
        </div>
      </header>
      <div className="whoami">
        {user?.full_name} · {ROLE_LABEL[role] || role}
      </div>
      <main><Outlet /></main>
      <footer className="footer">
        Hackathon prototype · synthetic data only · {t("decisionSupport")}
      </footer>
    </div>
  );
}
