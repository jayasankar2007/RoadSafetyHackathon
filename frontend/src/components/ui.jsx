import { useNow } from "../hooks";

export const PATHWAY = {
  IMMEDIATE_TRANSFER: { label: "Transfer now", tone: "critical" },
  SPECIALIST_REVIEW: { label: "Specialist review", tone: "urgent" },
  CT_REQUIRED: { label: "CT required", tone: "warn" },
  RETAIN_OBSERVE: { label: "Retain and observe", tone: "ok" },
};

export function Pill({ tone = "neutral", children }) {
  return <span className={`pill ${tone}`}>{children}</span>;
}

const STATUS_LABEL = {
  open: "Open", consultation_pending: "Waiting for neurosurgeon",
  referral_in_progress: "Transfer in progress", transferred: "Transferred",
  closed: "Closed (discharged)", responded: "Decided", timed_out: "No reply",
};

export function StatusPill({ status }) {
  const tone = {
    pending: "warn", responded: "ok", accepted: "ok", dispatched: "urgent",
    arrived: "ok", completed: "neutral", declined: "critical", timed_out: "critical",
    superseded: "neutral", cancelled: "critical", open: "neutral", consultation_pending: "warn",
    referral_in_progress: "urgent", transferred: "ok", closed: "neutral",
  }[status] || "neutral";
  return <Pill tone={tone}>{STATUS_LABEL[status] || String(status).replaceAll("_", " ")}</Pill>;
}

export function ErrorBox({ message }) {
  if (!message) return null;
  return <div className="error" role="alert">{message}</div>;
}

export function Countdown({ deadline }) {
  const now = useNow();
  if (!deadline) return null;
  const ms = new Date(deadline).getTime() - now;
  if (ms <= 0) return <Pill tone="critical">Overdue: escalating</Pill>;
  const m = Math.floor(ms / 60000);
  const s = Math.floor((ms % 60000) / 1000);
  return (
    <Pill tone={m < 2 ? "critical" : "warn"}>
      {m}:{String(s).padStart(2, "0")} left
    </Pill>
  );
}

export function AssessmentCard({ result, compact = false }) {
  if (!result) return null;
  const p = PATHWAY[result.pathway] || { label: result.pathway, tone: "neutral" };
  return (
    <section className={`assessment ${p.tone}`} aria-live="polite">
      <div className="assessment-head">
        <div>
          <div className="eyebrow">Suggested pathway</div>
          <div className="pathway">{p.label}</div>
        </div>
        <div className="gcs">
          <span>GCS</span><strong>{result.gcs_total}</strong>
          <small>{result.severity}</small>
        </div>
      </div>
      {result.alerts?.length > 0 && (
        <ul className="alerts">
          {result.alerts.map((a) => <li key={a.code}>{a.text}</li>)}
        </ul>
      )}
      <ul className="reasons">
        {result.reasons.map((r) => <li key={r.code}>{r.text}</li>)}
      </ul>
      {!compact && <p className="next"><strong>Next:</strong> {result.next_action}</p>}
      {!compact && result.not_recorded?.length > 0 && (
        <p className="muted small">
          Not recorded: {result.not_recorded.map((f) => f.replaceAll("_", " ")).join(", ")}
        </p>
      )}
      <p className="muted small">{result.disclaimer} · Rules {result.rule_set_version}</p>
    </section>
  );
}

const ACTION_TEXT = {
  WATCH_STARTED: "Safety net started",
  WATCH_CHECK: "Re-check recorded",
  WATCH_OVERDUE: "Re-check overdue: reminder sent",
  WATCH_ESCALATED: "Patient worsened: case reopened",
  WATCH_CLOSED: "Safety net closed",
  SPECIALIST_ALERTED: "Neurosurgeon alerted",
  SPECIALIST_TIMEOUT: "No reply before deadline",
  SPECIALIST_DECISION: "Neurosurgeon decided",
  DECISION_REVISED: "Neurosurgeon changed the decision",
  REFERRAL_CANCELLED: "Transfer cancelled: hospital told to stand down",
  SPECIALIST_FALLBACK: "Automatic fallback to hub",
  REFERRAL_CREATED: "Transfer request sent to hospital",
  REFERRAL_ACCEPTED: "Receiving hospital accepted",
  REFERRAL_DECLINED: "Receiving hospital declined",
  REFERRAL_DISPATCHED: "Ambulance dispatched",
  REFERRAL_ARRIVED: "Patient arrived",
  REFERRAL_COMPLETED: "Transfer completed",
};

function detailText(e) {
  const d = e.details || {};
  if (e.action === "SPECIALIST_ALERTED") return `${d.hospital || ""}, level ${d.escalation_level}, ${d.mode}`;
  if (e.action === "SPECIALIST_DECISION") return `${String(d.decision).replace("_", " ")}${d.minutes_to_decision != null ? `, after ${d.minutes_to_decision} min` : ""}`;
  if (e.action === "SPECIALIST_FALLBACK") return d.reason;
  if (e.action === "DECISION_REVISED") return `${String(d.before?.decision).replace("_", " ")} → ${String(d.after?.decision).replace("_", " ")}: ${d.reason}`;
  if (e.action === "REFERRAL_CANCELLED") return d.reason;
  if (e.action === "WATCH_CHECK") return `GCS ${d.previous_gcs ?? "?"} → ${d.gcs}`;
  if (e.action === "WATCH_OVERDUE") return `${d.minutes_late} min late`;
  if (e.action === "WATCH_STARTED") return `every ${d.interval_minutes} min`;
  return "";
}

export function Timeline({ entries }) {
  if (!entries?.length) return <p className="muted">No events yet.</p>;
  return (
    <ol className="timeline">
      {entries.map((e, i) => (
        <li key={`${e.at}-${i}`}>
          <time>{new Date(e.at).toLocaleTimeString()}</time>
          <div>
            <strong>{ACTION_TEXT[e.action] || e.action}</strong>
            <span className="muted"> · {e.actor}</span>
            {detailText(e) && <div className="small muted">{detailText(e)}</div>}
          </div>
        </li>
      ))}
    </ol>
  );
}
