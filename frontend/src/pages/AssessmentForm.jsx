import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, caseToken, errorText } from "../api";
import { AssessmentCard, ErrorBox } from "../components/ui";
import { useLang } from "../i18n";

const EYE = [[4, "Opens spontaneously"], [3, "To voice"], [2, "To pain"], [1, "None"]];
const VERBAL = [[5, "Oriented"], [4, "Confused"], [3, "Inappropriate words"],
  [2, "Sounds only"], [1, "None"]];
const MOTOR = [[6, "Obeys commands"], [5, "Localises pain"], [4, "Withdraws"],
  [3, "Abnormal flexion"], [2, "Extension"], [1, "None"]];
const PUPILS = [["both_reactive", "Both reactive"], ["one_unreactive", "One unreactive"],
  ["both_unreactive", "Both unreactive"]];
const CT = [["not_done", "Not done yet"], ["done", "Done"], ["unavailable", "No CT here"]];

const RISKS = [
  ["dangerous_mechanism", "Dangerous mechanism (rider/pedestrian struck, ejected, fall)"],
  ["suspected_open_or_depressed_fracture", "Suspected open or depressed skull fracture"],
  ["basal_skull_fracture_signs", "Signs of basal skull fracture (raccoon eyes, CSF leak)"],
  ["amnesia_before_impact_30min", "Amnesia ≥ 30 min before impact"],
  ["loss_of_consciousness", "Loss of consciousness"],
  ["on_anticoagulants", "On blood thinners"],
  ["post_injury_seizure", "Seizure after injury"],
];

const BLANK = {
  age_years: "", gcs_eye: 4, gcs_verbal: 5, gcs_motor: 6, pupils: "both_reactive",
  systolic_bp: "", heart_rate: "", spo2: "", hours_since_injury: "",
  vomiting_episodes: "", ct_status: "not_done", ct_intracranial_bleed: null,
  ct_midline_shift: null, ct_depressed_fracture: null,
  dangerous_mechanism: null, suspected_open_or_depressed_fracture: null,
  basal_skull_fracture_signs: null, amnesia_before_impact_30min: null,
  loss_of_consciousness: null, on_anticoagulants: null, post_injury_seizure: null,
  previous_gcs_total: null,
};

function Segmented({ options, value, onChange, name }) {
  return (
    <div className="segmented" role="radiogroup" aria-label={name}>
      {options.map(([v, label]) => (
        <button type="button" key={String(v)} role="radio" aria-checked={value === v}
                className={value === v ? "on" : ""} onClick={() => onChange(v)}>
          {typeof v === "number" && <b>{v}</b>} {label}
        </button>
      ))}
    </div>
  );
}

function YesNo({ value, onChange, label }) {
  return (
    <div className="yesno">
      <span>{label}</span>
      <div className="segmented small">
        <button type="button" className={value === true ? "on yes" : ""}
                onClick={() => onChange(value === true ? null : true)}>Yes</button>
        <button type="button" className={value === false ? "on" : ""}
                onClick={() => onChange(value === false ? null : false)}>No</button>
      </div>
    </div>
  );
}

const num = (v) => (v === "" || v === null || v === undefined ? null : Number(v));

function toPayload(f) {
  const out = { ...f };
  for (const k of ["age_years", "systolic_bp", "heart_rate", "spo2",
    "hours_since_injury", "vomiting_episodes"]) out[k] = num(f[k]);
  if (f.ct_status !== "done") {
    out.ct_intracranial_bleed = null;
    out.ct_midline_shift = null;
    out.ct_depressed_fracture = null;
  }
  return out;
}

export default function AssessmentForm() {
  const { caseId } = useParams();           // present when re-assessing
  const navigate = useNavigate();
  const { t } = useLang();
  const [form, setForm] = useState(BLANK);
  const [meta, setMeta] = useState({
    patient_code: `SYN-${new Date().toTimeString().slice(0, 8).replaceAll(":", "")}`,
    sex: "", injury_mechanism: "", note: "",
  });
  const [preview, setPreview] = useState(null);
  const [previewError, setPreviewError] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [hospital, setHospital] = useState(null);

  const set = (k) => (v) => setForm((f) => ({ ...f, [k]: v }));
  const setInput = (k) => (e) => set(k)(e.target.value);
  const gcs = form.gcs_eye + form.gcs_verbal + form.gcs_motor;

  useEffect(() => {
    api.get("/organizations/my-hospitals")
      .then((r) => setHospital(r.data[0] || null))
      .catch((e) => setError(errorText(e)));
  }, []);

  // Re-assessment: start from the last recorded values; remember last GCS.
  useEffect(() => {
    if (!caseId) return;
    api.get(`/decision-support/cases/${caseId}/evaluations`).then((r) => {
      const last = r.data.find((ev) => ev.input_data?.head_injury);
      if (!last) return;
      const prev = last.input_data.head_injury;
      const lastGcs = prev.gcs_eye + prev.gcs_verbal + prev.gcs_motor;
      setForm({ ...BLANK, ...Object.fromEntries(
        Object.entries(prev).map(([k, v]) => [k, v ?? BLANK[k]])),
      previous_gcs_total: lastGcs });
    }).catch((e) => setError(errorText(e)));
  }, [caseId]);

  // Live preview of the rules, a moment after the doctor stops typing.
  const payload = useMemo(() => toPayload(form), [form]);
  useEffect(() => {
    if (payload.age_years === null) { setPreview(null); return undefined; }
    const id = setTimeout(() => {
      api.post("/decision-support/assess", payload)
        .then((r) => { setPreview(r.data); setPreviewError(""); })
        .catch((e) => setPreviewError(errorText(e)));
    }, 350);
    return () => clearTimeout(id);
  }, [payload]);

  const submit = async (e) => {
    e.preventDefault();
    if (!hospital) { setError("Your account is not linked to a hospital."); return; }
    setBusy(true);
    setError("");
    try {
      let id = caseId;
      if (!id) {
        const patient = await api.post("/clinical/patients", {
          hospital_id: hospital.id, patient_code: meta.patient_code,
          age_years: payload.age_years, sex: meta.sex || null,
        });
        const hours = payload.hours_since_injury;
        const incident = hours !== null
          ? new Date(Date.now() - hours * 3600 * 1000).toISOString() : null;
        const created = await api.post("/clinical/cases", {
          patient_id: patient.data.id, originating_hospital_id: hospital.id,
          incident_at: incident, injury_mechanism: meta.injury_mechanism || null,
        });
        id = created.data.id;
      }
      await api.post(`/decision-support/cases/${id}/evaluate`, {
        head_injury: payload, clinician_note: meta.note || null,
      });
      navigate(`/doctor/case/${id}`);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="assess-layout" onSubmit={submit}>
      <div className="assess-form">
        <h1>{caseId ? `Re-assess ${caseToken(caseId)}` : t("newCase")}</h1>
        {caseId && form.previous_gcs_total && (
          <p className="muted">Previous GCS: {form.previous_gcs_total}. A fall of 2 or
            more triggers immediate transfer.</p>
        )}
        {hospital && <p className="muted">At {hospital.name}
          {!hospital.ct_available && " · no CT on site"}</p>}

        {!caseId && (
          <fieldset>
            <legend>{t("patient")}</legend>
            <div className="grid3">
              <label>Patient code (no names)
                <input value={meta.patient_code} required minLength={2}
                       onChange={(e) => setMeta({ ...meta, patient_code: e.target.value })} />
              </label>
              <label>Sex
                <select value={meta.sex} onChange={(e) => setMeta({ ...meta, sex: e.target.value })}>
                  <option value="">—</option><option>male</option><option>female</option>
                  <option>other</option>
                </select>
              </label>
              <label>Injury
                <input value={meta.injury_mechanism} placeholder="e.g. Bike vs lorry"
                       onChange={(e) => setMeta({ ...meta, injury_mechanism: e.target.value })} />
              </label>
            </div>
          </fieldset>
        )}

        <fieldset>
          <legend>Age and time</legend>
          <div className="grid3">
            <label>Age (years)
              <input type="number" min="0" max="120" required value={form.age_years}
                     onChange={setInput("age_years")} />
            </label>
            <label>Hours since injury
              <input type="number" min="0" step="0.25" value={form.hours_since_injury}
                     onChange={setInput("hours_since_injury")} />
            </label>
          </div>
        </fieldset>

        <fieldset>
          <legend>Glasgow Coma Scale <span className="gcs-live">GCS {gcs}</span></legend>
          <div className="field-label">{t("eye")}</div>
          <Segmented name="eye" options={EYE} value={form.gcs_eye} onChange={set("gcs_eye")} />
          <div className="field-label">{t("verbal")}</div>
          <Segmented name="verbal" options={VERBAL} value={form.gcs_verbal}
                     onChange={set("gcs_verbal")} />
          <div className="field-label">{t("motor")}</div>
          <Segmented name="motor" options={MOTOR} value={form.gcs_motor}
                     onChange={set("gcs_motor")} />
        </fieldset>

        <fieldset>
          <legend>{t("pupils")}</legend>
          <Segmented name="pupils" options={PUPILS} value={form.pupils} onChange={set("pupils")} />
        </fieldset>

        <fieldset>
          <legend>{t("vitals")}</legend>
          <div className="grid3">
            <label>Systolic BP <input type="number" min="0" max="300" value={form.systolic_bp}
                                      onChange={setInput("systolic_bp")} /></label>
            <label>Pulse <input type="number" min="0" max="300" value={form.heart_rate}
                                onChange={setInput("heart_rate")} /></label>
            <label>SpO₂ % <input type="number" min="0" max="100" value={form.spo2}
                                 onChange={setInput("spo2")} /></label>
          </div>
        </fieldset>

        <fieldset>
          <legend>{t("ct")}</legend>
          <Segmented name="ct" options={CT} value={form.ct_status} onChange={set("ct_status")} />
          {form.ct_status === "done" && (
            <div className="checks">
              <YesNo label="Intracranial bleed" value={form.ct_intracranial_bleed}
                     onChange={set("ct_intracranial_bleed")} />
              <YesNo label="Midline shift" value={form.ct_midline_shift}
                     onChange={set("ct_midline_shift")} />
              <YesNo label="Depressed skull fracture" value={form.ct_depressed_fracture}
                     onChange={set("ct_depressed_fracture")} />
            </div>
          )}
        </fieldset>

        <fieldset>
          <legend>{t("riskFactors")}</legend>
          <label className="inline">Vomiting episodes
            <input type="number" min="0" value={form.vomiting_episodes}
                   onChange={setInput("vomiting_episodes")} />
          </label>
          <div className="checks">
            {RISKS.map(([k, label]) => (
              <YesNo key={k} label={label} value={form[k]} onChange={set(k)} />
            ))}
          </div>
        </fieldset>

        <label>Note for the specialist (optional)
          <textarea rows={2} value={meta.note}
                    onChange={(e) => setMeta({ ...meta, note: e.target.value })} />
        </label>
      </div>

      <aside className="assess-side">
        {preview ? <AssessmentCard result={preview} /> : (
          <div className="card muted">Enter the age to see the suggested pathway.</div>
        )}
        <ErrorBox message={previewError || error} />
        <button className="primary block" disabled={busy || !preview}>
          {busy ? "Saving…" : t("getDecision")}
        </button>
        {caseId && <Link to={`/doctor/case/${caseId}`} className="muted">Cancel</Link>}
      </aside>
    </form>
  );
}
