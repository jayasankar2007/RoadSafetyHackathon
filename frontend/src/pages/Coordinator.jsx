import { useState } from "react";
import { api, errorText } from "../api";
import { ErrorBox, Pill } from "../components/ui";
import { usePolling } from "../hooks";

export default function Coordinator() {
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const { data, error: loadError } = usePolling(async () => {
    const [roster, hospitals] = await Promise.all([
      api.get("/consultations/roster"), api.get("/organizations/hospitals")]);
    return { roster: roster.data, hospitals: hospitals.data };
  }, 8000);

  const run = async () => {
    setError("");
    try { setResult((await api.post("/consultations/escalations/run")).data); }
    catch (e) { setError(errorText(e)); }
  };

  const name = Object.fromEntries((data?.hospitals || []).map((h) => [h.id, h.name]));
  const now = Date.now();

  return (
    <div>
      <h1>District overview</h1>
      <ErrorBox message={error || loadError} />
      <section className="card">
        <h2>Escalation</h2>
        <p className="muted">The server checks for unanswered requests automatically.
          Use this to run the check now.</p>
        <button className="primary" onClick={run}>Run escalation check now</button>
        {result && <p>Timed out: {result.timed_out} · escalated: {result.escalated} ·
          fallbacks to hub: {result.fallbacks}</p>}
      </section>

      <section className="card">
        <h2>Hospitals</h2>
        <table>
          <thead><tr><th>Hospital</th><th>Neurosurgery</th><th>CT</th><th>Theatre</th>
            <th>ICU beds</th><th>Updated</th></tr></thead>
          <tbody>
            {(data?.hospitals || []).map((h) => (
              <tr key={h.id}>
                <td>{h.name}</td><td>{h.has_neurosurgeon ? "Yes" : "No"}</td>
                <td>{h.ct_available ? "Yes" : "No"}</td><td>{h.ot_available ? "Yes" : "No"}</td>
                <td>{h.icu_beds_available}</td>
                <td className="small muted">{h.capacity_updated_at
                  ? new Date(h.capacity_updated_at).toLocaleString() : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="card">
        <h2>On-call roster</h2>
        <table>
          <thead><tr><th>Hospital</th><th>Shift</th><th>Status</th><th>Last alerted</th></tr></thead>
          <tbody>
            {(data?.roster || []).map((s) => {
              const onShift = new Date(s.starts_at) <= now && new Date(s.ends_at) > now;
              return (
                <tr key={s.id}>
                  <td>{name[s.hospital_id]}</td>
                  <td className="small">{new Date(s.starts_at).toLocaleString()} →{" "}
                    {new Date(s.ends_at).toLocaleString()}</td>
                  <td>{!onShift ? <Pill>off shift</Pill> : s.is_available
                    ? <Pill tone="ok">available</Pill> : <Pill tone="warn">busy</Pill>}</td>
                  <td className="small muted">{s.last_alerted_at
                    ? new Date(s.last_alerted_at).toLocaleTimeString() : "—"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>
    </div>
  );
}
