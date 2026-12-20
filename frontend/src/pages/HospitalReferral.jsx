import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, errorText } from "../api";
import { AssessmentCard, ErrorBox, StatusPill } from "../components/ui";
import { usePolling } from "../hooks";
import { useLang } from "../i18n";

export default function HospitalReferral() {
  const { referralId } = useParams();
  const { t } = useLang();
  const [response, setResponse] = useState("Accepted. Team on standby.");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const { data, error: loadError, reload } = usePolling(
    () => api.get(`/referrals/${referralId}/summary`).then((r) => r.data),
    4000, [referralId]);

  if (loadError && !data) return <ErrorBox message={loadError} />;
  if (!data) return <p className="muted">Loading…</p>;
  const r = data.referral;

  const act = async (path, body) => {
    setBusy(true);
    setError("");
    try { await api.post(`/referrals/${referralId}/${path}`, body); await reload(); }
    catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  };

  return (
    <div className="case-layout">
      <div>
        <div className="page-head">
          <div>
            <h1>{data.case_token}</h1>
            <p className="muted">From {data.from_hospital} · about {data.travel_minutes} min away</p>
          </div>
          <StatusPill status={r.status} />
        </div>
        <section className="card facts">
          <div><span>Patient</span><strong>{data.patient.age_years ?? "?"} y {data.patient.sex || ""}</strong></div>
          <div><span>Injury</span><strong>{data.injury_mechanism || "—"}</strong></div>
          <div><span>Reason</span><strong>{r.referral_reason}</strong></div>
          {data.specialist_instructions && (
            <div><span>Neurosurgeon</span><strong>{data.specialist_instructions}</strong></div>
          )}
        </section>
        <AssessmentCard result={data.assessment?.result} compact />
      </div>

      <aside className="card">
        <h2>Action</h2>
        {r.status === "pending" && (
          <>
            <label>Message to the referring doctor
              <textarea rows={2} value={response} onChange={(e) => setResponse(e.target.value)} />
            </label>
            <div className="row">
              <button className="primary" disabled={busy}
                      onClick={() => act("accept", { response })}>{t("accept")}</button>
              <button className="ghost danger" disabled={busy}
                      onClick={() => act("decline", { response: response === "Accepted. Team on standby." ? "Unable to accept: no capacity." : response })}>
                {t("decline")}</button>
            </div>
          </>
        )}
        {r.status === "accepted" && <p>Accepted. Waiting for the ambulance to leave.</p>}
        {r.status === "dispatched" && (
          <button className="primary" disabled={busy} onClick={() => act("arrival")}>
            Patient has arrived</button>
        )}
        {r.status === "arrived" && (
          <button className="primary" disabled={busy} onClick={() => act("complete")}>
            Handover complete</button>
        )}
        {["completed", "declined"].includes(r.status) && (
          <p className="muted">This referral is {r.status}.</p>
        )}
        {r.status === "cancelled" && (
          <div className="error">Transfer cancelled: the neurosurgeon changed the
            decision. Stand down for this patient.</div>
        )}
        <ErrorBox message={error} />
        <Link to="/hospital">Back to incoming</Link>
      </aside>
    </div>
  );
}
