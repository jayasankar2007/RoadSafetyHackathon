import { useState } from "react";
import { Link } from "react-router-dom";
import { api, caseToken, errorText } from "../api";
import { Countdown, ErrorBox, Pill, StatusPill } from "../components/ui";
import { usePolling } from "../hooks";
import { useLang } from "../i18n";

export default function SpecialistHome() {
  const { t } = useLang();
  const [available, setAvailable] = useState(true);
  const [error, setError] = useState("");
  const { data, error: loadError } = usePolling(
    () => api.get("/consultations/my-assignments").then((r) => r.data), 4000);

  const toggle = async () => {
    try {
      await api.patch("/consultations/roster/me/availability",
        { is_available: !available });
      setAvailable(!available);
    } catch (e) { setError(errorText(e)); }
  };

  const pending = (data || []).filter((c) => c.status === "pending");
  const past = (data || []).filter((c) => c.status !== "pending");

  return (
    <div>
      <div className="page-head">
        <h1>{t("myRequests")}</h1>
        <button className={available ? "ghost" : "primary danger"} onClick={toggle}>
          {available ? `● ${t("available")}` : `○ ${t("busy")}: tap when free`}
        </button>
      </div>
      <ErrorBox message={error || loadError} />
      {pending.length === 0 && <div className="card empty">No requests waiting.</div>}
      <div className="list">
        {pending.map((c) => (
          <Link key={c.id} to={`/specialist/${c.id}`}
                className={`card row-link ${c.urgency === "critical" ? "critical-row" : ""}`}>
            <div>
              <strong>{caseToken(c.case_id)}</strong>{" "}
              <Pill tone={c.urgency === "critical" ? "critical" : "urgent"}>{c.urgency}</Pill>
              {c.mode === "broadcast" && <Pill>first reply wins</Pill>}
              <div className="small">{c.question}</div>
            </div>
            <Countdown deadline={c.deadline_at} />
          </Link>
        ))}
      </div>
      {past.length > 0 && (
        <>
          <h2>Earlier</h2>
          <div className="list">
            {past.slice(0, 10).map((c) => (
              <Link key={c.id} to={`/specialist/${c.id}`} className="card row-link">
                <span>{caseToken(c.case_id)} {c.decision &&
                  <span className="muted">· {c.decision.replace("_", " ")}</span>}</span>
                <StatusPill status={c.status} />
              </Link>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
