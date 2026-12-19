import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, caseToken, errorText } from "../api";
import { ErrorBox, StatusPill } from "../components/ui";
import { usePolling } from "../hooks";
import { useLang } from "../i18n";

function CapacityForm({ hospital, onSaved }) {
  const { t } = useLang();
  const [form, setForm] = useState(null);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  // Fill the form once per hospital; later polls must not overwrite edits.
  const hospitalId = hospital?.id;
  useEffect(() => {
    if (hospital) {
      setForm({ ct_available: hospital.ct_available, ot_available: hospital.ot_available,
        icu_beds_available: hospital.icu_beds_available });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hospitalId]);
  if (!hospital || !form) return null;

  const save = async () => {
    setError("");
    try {
      await api.patch(`/organizations/hospitals/${hospital.id}/capacity`, {
        ...form, icu_beds_available: Number(form.icu_beds_available) });
      setMsg(`Saved at ${new Date().toLocaleTimeString()}`);
      onSaved();
    } catch (e) { setError(errorText(e)); }
  };

  return (
    <section className="card">
      <h2>{t("capacity")}</h2>
      <p className="muted small">Neurosurgeon ranking uses this. Update it when it changes.</p>
      <label className="check"><input type="checkbox" checked={form.ct_available}
        onChange={(e) => setForm({ ...form, ct_available: e.target.checked })} /> CT scanner working</label>
      <label className="check"><input type="checkbox" checked={form.ot_available}
        onChange={(e) => setForm({ ...form, ot_available: e.target.checked })} /> Operating theatre free</label>
      <label className="inline">ICU beds free
        <input type="number" min="0" value={form.icu_beds_available}
               onChange={(e) => setForm({ ...form, icu_beds_available: e.target.value })} />
      </label>
      <button className="primary" onClick={save}>Save capacity</button>
      {msg && <span className="muted small"> {msg}</span>}
      <ErrorBox message={error} />
    </section>
  );
}

export default function HospitalHome() {
  const { t } = useLang();
  const { data, error, reload } = usePolling(async () => {
    const [incoming, hospitals] = await Promise.all([
      api.get("/referrals/incoming"), api.get("/organizations/my-hospitals")]);
    return { incoming: incoming.data, hospital: hospitals.data[0] || null };
  }, 4000);

  const active = (data?.incoming || []).filter((r) =>
    ["pending", "accepted", "dispatched", "arrived"].includes(r.status));
  const done = (data?.incoming || []).filter((r) => !active.includes(r));

  return (
    <div className="case-layout">
      <div>
        <div className="page-head">
          <div>
            <h1>{t("incoming")}</h1>
            {data?.hospital && <p className="muted">{data.hospital.name}</p>}
          </div>
        </div>
        <ErrorBox message={error} />
        {active.length === 0 && <div className="card empty">No incoming patients.</div>}
        <div className="list">
          {active.map((r) => (
            <Link key={r.id} to={`/hospital/referrals/${r.id}`}
                  className={`card row-link ${r.status === "pending" ? "critical-row" : ""}`}>
              <div>
                <strong>{caseToken(r.case_id)}</strong>
                <div className="small">{r.referral_reason}</div>
              </div>
              <StatusPill status={r.status} />
            </Link>
          ))}
        </div>
        {done.length > 0 && (
          <>
            <h2>Earlier</h2>
            <div className="list">
              {done.slice(0, 10).map((r) => (
                <Link key={r.id} to={`/hospital/referrals/${r.id}`} className="card row-link">
                  <span>{caseToken(r.case_id)}</span><StatusPill status={r.status} />
                </Link>
              ))}
            </div>
          </>
        )}
      </div>
      <CapacityForm hospital={data?.hospital} onSaved={reload} />
    </div>
  );
}
