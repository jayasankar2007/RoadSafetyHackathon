import { Link } from "react-router-dom";
import { api, caseToken } from "../api";
import { ErrorBox, StatusPill } from "../components/ui";
import { usePolling } from "../hooks";
import { useLang } from "../i18n";

export default function DoctorHome() {
  const { t } = useLang();
  const { data, error, loading } = usePolling(async () => {
    const hospitals = (await api.get("/organizations/my-hospitals")).data;
    if (!hospitals.length) return { hospital: null, cases: [] };
    const cases = (await api.get("/clinical/cases",
      { params: { hospital_id: hospitals[0].id } })).data;
    return { hospital: hospitals[0], cases };
  }, 8000);

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>{t("cases")}</h1>
          {data?.hospital && <p className="muted">{data.hospital.name}</p>}
        </div>
        <Link className="primary button" to="/doctor/new">+ {t("newCase")}</Link>
      </div>
      <ErrorBox message={error} />
      {loading && !data && <p className="muted">Loading…</p>}
      {data?.cases?.length === 0 && (
        <div className="card empty">No cases yet. Start one with “{t("newCase")}”.</div>
      )}
      <div className="list">
        {data?.cases?.map((c) => (
          <Link key={c.id} to={`/doctor/case/${c.id}`} className="card row-link">
            <div>
              <strong>{caseToken(c.id)}</strong>
              <div className="muted small">{c.injury_mechanism || "Head injury"} ·{" "}
                {new Date(c.created_at).toLocaleString()}</div>
            </div>
            <StatusPill status={c.case_status} />
          </Link>
        ))}
      </div>
    </div>
  );
}
