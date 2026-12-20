import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, caseToken, errorText } from "../api";
import {
  AssessmentCard, Countdown, ErrorBox, Pill, StatusPill, Timeline,
} from "../components/ui";
import { usePolling } from "../hooks";
import { useLang } from "../i18n";

const DECISION_LABEL = {
  retain: "Retain here", transfer: "Transfer", send_resource: "Send resource",
};

function defaultQuestion(result) {
  if (!result) return "Head injury: please advise retain or transfer.";
  const reasons = result.reasons
    .filter((r) => !["SEVERE_TBI", "MODERATE_TBI"].includes(r.code))
    .map((r) => r.text.split(":")[0].replace(/\.$/, ""));
  const alerts = (result.alerts || []).map((a) => a.text.split(":")[0]);
  const parts = [`GCS ${result.gcs_total} (${result.severity})`, ...reasons, ...alerts];
  return `${parts.join(". ")}. Retain or transfer?`;
}

export default function CasePage() {
  const { caseId } = useParams();
  const { t } = useLang();
  const [actionError, setActionError] = useState("");
  const [busy, setBusy] = useState(false);
  const [question, setQuestion] = useState(null);

  const { data, error, reload } = usePolling(async () => {
    const [kase, evaluations, consultations, referrals, timeline, hospitals, watch] =
      await Promise.all([
        api.get(`/clinical/cases/${caseId}`),
        api.get(`/decision-support/cases/${caseId}/evaluations`),
        api.get(`/consultations/cases/${caseId}`),
        api.get("/referrals/outgoing"),
        api.get(`/consultations/cases/${caseId}/timeline`),
        api.get("/organizations/hospitals"),
        api.get(`/consultations/cases/${caseId}/watch`),
      ]);
    const latest = evaluations.data.find((ev) => ev.actions?.[0]?.assessment);
    return {
      kase: kase.data,
      result: latest?.actions[0].assessment || null,
      consultations: consultations.data,
      referrals: referrals.data.filter((r) => r.case_id === caseId),
      timeline: timeline.data,
      hospitalName: Object.fromEntries(hospitals.data.map((h) => [h.id, h.name])),
      watch: watch.data,
    };
  }, 4000, [caseId]);

  if (error && !data) return <ErrorBox message={error} />;
  if (!data) return <p className="muted">Loading…</p>;

  const { kase, result, consultations, referrals, timeline, hospitalName, watch } = data;
  const pending = consultations.filter((c) => c.status === "pending");
  const decided = consultations.find((c) => c.status === "responded");
  const referral = referrals.find((r) => r.status !== "cancelled") || referrals[0];
  const urgency = result?.urgency || "urgent";
  const canRequest = !pending.length && !decided && !referral && !!result;
  const lowPriority = result && ["RETAIN_OBSERVE", "CT_REQUIRED"].includes(result.pathway);

  const act = async (fn) => {
    setBusy(true);
    setActionError("");
    try { await fn(); await reload(); } catch (e) { setActionError(errorText(e)); }
    finally { setBusy(false); }
  };

  const requestSpecialist = () => act(() => api.post("/consultations/request", {
    case_id: caseId, urgency, question: question ?? defaultQuestion(result),
  }));
  const stopWatch = () => act(() => api.post(`/consultations/cases/${caseId}/watch/close`));
  const downloadLetter = () => act(async () => {
    const r = await api.get(`/consultations/cases/${caseId}/referral-letter`,
      { responseType: "blob" });
    const url = URL.createObjectURL(r.data);
    const link = document.createElement("a");
    link.href = url;
    link.download = `referral-${caseToken(caseId)}.pdf`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  });
  const dispatch = () => act(() => api.post(`/referrals/${referral.id}/dispatch`,
    { dispatch_notes: "Ambulance dispatched" }));

  return (
    <div className="case-layout">
      <div>
        <div className="page-head">
          <div>
            <h1>{caseToken(kase.id)}</h1>
            <p className="muted">{kase.injury_mechanism || "Head injury"} ·{" "}
              opened {new Date(kase.created_at).toLocaleTimeString()}</p>
          </div>
          <StatusPill status={kase.case_status} />
        </div>

        <AssessmentCard result={result} />
        {watch && (
          <section className={`card safety ${watch.status}`}>
            <div className="page-head">
              <div>
                <div className="eyebrow">Safety net</div>
                <h2>
                  {watch.status === "active" && "Watching this retained patient"}
                  {watch.status === "escalated" && "Patient worsened: case reopened automatically"}
                  {watch.status === "closed" && "Safety net closed"}
                </h2>
              </div>
              {watch.status === "active" && <Countdown deadline={watch.next_due_at} />}
            </div>
            {watch.status === "active" && (
              <p>Re-check GCS and pupils every {watch.interval_minutes} min.
                Last GCS {watch.last_gcs ?? "—"} · {watch.checks_done} re-check(s) done
                {watch.missed_alerts > 0 && <> · <strong>{watch.missed_alerts} reminder(s) missed</strong></>}.
                If GCS falls by 2 or a pupil changes, the neurosurgeons are alerted at once.</p>
            )}
            {watch.status !== "active" && watch.closed_reason && (
              <p className="muted">{watch.closed_reason}</p>
            )}
          </section>
        )}
        <div className="row">
          <Link className={`button ${watch?.status === "active" ? "primary" : "ghost"}`}
                to={`/doctor/case/${caseId}/reassess`}>
            {watch?.status === "active" ? "Record re-check now" : "Record new observations (re-assess)"}
          </Link>
          {watch?.status === "active" && (
            <button className="ghost" disabled={busy} onClick={stopWatch}>
              Discharge patient (stop re-checks)</button>
          )}
          <button className="ghost" disabled={busy} onClick={downloadLetter}>
            Download referral letter (PDF)</button>
        </div>

        <section className="card">
          <h2>{decided || pending.length ? "Neurosurgeon" : t("alertSpecialist")}</h2>
          {canRequest && lowPriority && (
            <p className="muted">
              {result.pathway === "RETAIN_OBSERVE"
                ? "Low risk: the rules suggest retaining and observing. You can still ask a neurosurgeon if you are concerned."
                : "Do the CT here first, then re-assess with the findings. You can still ask a neurosurgeon."}
            </p>
          )}
          {canRequest && (
            <>
              {result.pathway === "IMMEDIATE_TRANSFER" && (
                <p><Pill tone="critical">Critical</Pill> Start stabilising for transfer now.
                  The top 3 on-call neurosurgeons are alerted at once; the first to reply
                  takes the case.</p>
              )}
              <label>Question for the neurosurgeon
                <textarea rows={3} value={question ?? defaultQuestion(result)}
                          onChange={(e) => setQuestion(e.target.value)} />
              </label>
              <button className={`${lowPriority ? "ghost" : "primary"} ${urgency === "critical" ? "danger" : ""}`}
                      disabled={busy} onClick={requestSpecialist}>
                {busy ? "Alerting…" : `${t("alertSpecialist")} (${urgency})`}
              </button>
            </>
          )}
          {!result && <p className="muted">Save an assessment first.</p>}
          {pending.length > 0 && (
            <div>
              <p>Waiting for {pending.length > 1 ? `${pending.length} neurosurgeons` :
                "the neurosurgeon"} (round {pending[0].escalation_level + 1}).{" "}
                <Countdown deadline={pending[0].deadline_at} /></p>
              <p className="muted small">No reply in time alerts the next surgeon
                automatically; after the last round the case goes to the nearest hub.</p>
            </div>
          )}
          {decided && (
            <div className={`decision ${decided.decision}`}>
              <div className="eyebrow">Neurosurgeon decision</div>
              <div className="pathway">{DECISION_LABEL[decided.decision]}
                {decided.destination_hospital_id &&
                  ` → ${hospitalName[decided.destination_hospital_id]}`}
                {decided.resource_type && `: ${decided.resource_type}`}</div>
              {decided.instructions && <p>{decided.instructions}</p>}
              <p className="muted small">at {new Date(decided.responded_at).toLocaleTimeString()}</p>
            </div>
          )}
          <ErrorBox message={actionError} />
        </section>

        {referral && (
          <section className="card">
            <h2>Transfer</h2>
            <p>To <strong>{hospitalName[referral.receiving_hospital_id]}</strong>{" "}
              <StatusPill status={referral.status} /></p>
            {referral.receiving_hospital_response && (
              <p className="muted">Hospital: “{referral.receiving_hospital_response}”</p>
            )}
            {referral.status === "pending" && <p className="muted">Waiting for the
              receiving hospital to accept.</p>}
            {referral.status === "dispatched" && <p className="muted">Ambulance on the
              way. The status changes when the hospital confirms arrival.</p>}
            {referral.status === "arrived" && <p>Patient has arrived at the receiving
              hospital.</p>}
            {referral.status === "completed" && <p>Handover complete. This case is
              finished on your side.</p>}
            {referral.status === "accepted" && (
              <button className="primary" disabled={busy} onClick={dispatch}>
                Ambulance has left: mark dispatched
              </button>
            )}
            {referral.status === "declined" && <p>Declined. Ask the neurosurgeon or
              coordinator for another destination.</p>}
            {referral.status === "cancelled" && <p>Cancelled: the neurosurgeon changed
              the decision. See the timeline.</p>}
          </section>
        )}
      </div>

      <aside className="card">
        <h2>{t("timeline")}</h2>
        <Timeline entries={timeline} />
      </aside>
    </div>
  );
}
