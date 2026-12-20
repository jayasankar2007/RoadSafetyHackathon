import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, caseToken, errorText } from "../api";
import { AssessmentCard, Countdown, ErrorBox, Pill, StatusPill } from "../components/ui";
import { usePolling } from "../hooks";
import { useLang } from "../i18n";

const RESOURCES = ["Blood units", "Remote guidance (video call)",
  "Specialist visit", "Portable ventilator", "Other"];

export default function SpecialistCase() {
  const { consultationId } = useParams();
  const { t } = useLang();
  const [choice, setChoice] = useState(null);
  const [destination, setDestination] = useState("");
  const [resource, setResource] = useState(RESOURCES[0]);
  const [instructions, setInstructions] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [revising, setRevising] = useState(false);
  const [reason, setReason] = useState("");

  const { data, error: loadError, reload } = usePolling(
    () => api.get(`/consultations/${consultationId}/details`).then((r) => r.data),
    4000, [consultationId]);

  if (loadError && !data) return <ErrorBox message={loadError} />;
  if (!data) return <p className="muted">Loading…</p>;

  const { consultation: c, patient, origin_hospital: origin, assessment,
    destinations, requested_by: requester, case: kase } = data;
  const open = c.status === "pending" || revising;
  const input = assessment?.input || {};

  const submit = async () => {
    setBusy(true);
    setError("");
    try {
      const body = {
        decision: choice,
        instructions: instructions || null,
        destination_hospital_id: choice === "transfer" ? destination : null,
        resource_type: choice === "send_resource" ? resource : null,
      };
      if (revising) {
        await api.post(`/consultations/${consultationId}/revise`, { ...body, reason });
        setRevising(false);
        setReason("");
      } else {
        await api.post(`/consultations/${consultationId}/decision`, body);
      }
      await reload();
    } catch (e) { setError(errorText(e)); await reload(); }
    finally { setBusy(false); }
  };

  const ready = choice && (choice !== "transfer" || destination) &&
    (!revising || reason.trim().length >= 5);

  const startRevising = () => {
    setChoice(c.decision);
    setDestination(c.destination_hospital_id || "");
    setResource(c.resource_type || RESOURCES[0]);
    setInstructions(c.instructions || "");
    setRevising(true);
  };

  return (
    <div className="case-layout">
      <div>
        <div className="page-head">
          <div>
            <h1>{caseToken(c.case_id)}</h1>
            <p className="muted">{origin.name} · Dr {requester.full_name.replace(/^Dr\.? /, "")}</p>
          </div>
          <div className="stack-right">
            <Pill tone={c.urgency === "critical" ? "critical" : "urgent"}>{c.urgency}</Pill>
            {c.status === "pending" ? <Countdown deadline={c.deadline_at} />
              : <StatusPill status={c.status} />}
          </div>
        </div>

        <section className="card facts">
          <div><span>Patient</span><strong>{patient.age_years ?? "?"} y {patient.sex || ""}</strong></div>
          <div><span>Injury</span><strong>{kase.injury_mechanism || "—"}</strong></div>
          <div><span>Pupils</span><strong>{(input.pupils || "—").replaceAll("_", " ")}</strong></div>
          <div><span>BP / SpO₂</span><strong>{input.systolic_bp ?? "—"} / {input.spo2 ?? "—"}</strong></div>
          <div><span>CT</span><strong>{(input.ct_status || "—").replace("_", " ")}
            {input.ct_status === "done" && ` (bleed ${input.ct_intracranial_bleed ? "yes" : "no"},
             shift ${input.ct_midline_shift ? "yes" : "no"})`}</strong></div>
          <div><span>Their CT / theatre</span>
            <strong>{origin.ct_available ? "CT yes" : "No CT"} · {origin.ot_available ? "OT yes" : "No OT"}</strong></div>
        </section>
        <p className="question">“{c.question}”</p>
        {assessment?.note && <p className="muted">Note: {assessment.note}</p>}
        <AssessmentCard result={assessment?.result} compact />
      </div>

      <aside className="card decide">
        <h2>Your decision</h2>
        {!open && (
          <div className={`decision ${c.decision || ""}`}>
            {c.status === "responded" ? (
              <>
                <div className="pathway">{{ retain: t("retain"), transfer: t("transfer"),
                  send_resource: t("sendResource") }[c.decision]}
                  {c.decision === "transfer" && ` → ${destinations.find((d) => d.id === c.destination_hospital_id)?.name || ""}`}
                  {c.decision === "send_resource" && `: ${c.resource_type}`}</div>
                {c.instructions && <p>{c.instructions}</p>}
              </>
            ) : c.status === "superseded" ? (
              <p>Another neurosurgeon already took this case. No action needed.</p>
            ) : (
              <p>This request {c.status.replace("_", " ")}; it was passed on automatically.</p>
            )}
            {data.can_revise && (
              <button className="ghost" onClick={startRevising}>Revise decision</button>
            )}
            {c.status === "responded" && !data.can_revise && (
              <p className="muted small">The patient is on the way; call the receiving
                hospital directly to change anything.</p>
            )}
            <Link to="/specialist">Back to requests</Link>
          </div>
        )}
        {open && (
          <>
            {revising && (
              <p className="muted small">Changing your decision keeps the original in the
                record. A cancelled transfer tells the hospital to stand down.</p>
            )}
            <div className="three">
              <button className={`big retain ${choice === "retain" ? "on" : ""}`}
                      onClick={() => setChoice("retain")}>{t("retain")}</button>
              <button className={`big transfer ${choice === "transfer" ? "on" : ""}`}
                      onClick={() => setChoice("transfer")}>{t("transfer")}</button>
              <button className={`big resource ${choice === "send_resource" ? "on" : ""}`}
                      onClick={() => setChoice("send_resource")}>{t("sendResource")}</button>
            </div>
            {choice === "transfer" && (
              <label>Destination
                <select value={destination} onChange={(e) => setDestination(e.target.value)}>
                  <option value="">Choose a hospital…</option>
                  {destinations.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name} · {d.travel_minutes} min
                      {d.has_neurosurgeon ? " · neurosurgery" : ""}
                      {d.icu_beds_available ? ` · ${d.icu_beds_available} ICU` : " · no ICU bed"}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {choice === "send_resource" && (
              <label>Resource
                <select value={resource} onChange={(e) => setResource(e.target.value)}>
                  {RESOURCES.map((r) => <option key={r}>{r}</option>)}
                </select>
              </label>
            )}
            {choice && (
              <label>Instructions for the duty doctor
                <textarea rows={3} value={instructions}
                          placeholder="e.g. Observe GCS every 30 min; intubate if GCS ≤ 8"
                          onChange={(e) => setInstructions(e.target.value)} />
              </label>
            )}
            {revising && (
              <label>Reason for the change (required)
                <input value={reason} placeholder="e.g. Repeat CT shows no bleed"
                       onChange={(e) => setReason(e.target.value)} />
              </label>
            )}
            <ErrorBox message={error} />
            {revising && reason.trim().length < 5 && (
              <p className="muted small">Pick the new decision, then type a reason
                (at least 5 letters) to enable the button.</p>
            )}
            <button className="primary block" disabled={!ready || busy} onClick={submit}>
              {busy ? "Sending…" : revising ? "Send revised decision" : "Send decision"}
            </button>
            {revising && (
              <button className="ghost block" onClick={() => setRevising(false)}>Cancel</button>
            )}
          </>
        )}
      </aside>
    </div>
  );
}
