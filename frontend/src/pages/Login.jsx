import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { errorText } from "../api";
import { ROLE_HOME, primaryRole, useAuth } from "../auth";
import { ErrorBox } from "../components/ui";
import { useLang } from "../i18n";

const DEMO_ACCOUNTS = [
  ["doctor@demo.ror", "Duty doctor (Sriperumbudur)"],
  ["neuro1@demo.ror", "Neurosurgeon (Chengalpattu)"],
  ["neuro2@demo.ror", "Neurosurgeon (Chennai)"],
  ["hub1@demo.ror", "Receiving hospital (Chengalpattu)"],
  ["hub2@demo.ror", "Receiving hospital (Chennai)"],
  ["coordinator@demo.ror", "District coordinator"],
];

export default function Login() {
  const { login } = useAuth();
  const { t, lang, toggle } = useLang();
  const navigate = useNavigate();
  const [email, setEmail] = useState("doctor@demo.ror");
  const [password, setPassword] = useState("Demo@1234");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const user = await login(email, password);
      navigate(ROLE_HOME[primaryRole(user)] || "/");
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login-wrap">
      <form className="card login" onSubmit={submit}>
        <div className="login-head">
          <h1 className="brand big">Refer<span>or</span>Retain</h1>
          <button type="button" className="ghost" onClick={toggle}>
            {lang === "en" ? "தமிழ்" : "English"}
          </button>
        </div>
        <p className="muted">
          A specialist decision before the patient moves. Head-injury referral
          support for district hospitals.
        </p>
        <label>{t("email")}
          <input type="email" value={email} autoComplete="username"
                 onChange={(e) => setEmail(e.target.value)} required />
        </label>
        <label>{t("password")}
          <input type="password" value={password} autoComplete="current-password"
                 onChange={(e) => setPassword(e.target.value)} required />
        </label>
        <ErrorBox message={error} />
        <button className="primary" disabled={busy}>{busy ? "…" : t("signIn")}</button>

        <div className="demo-accounts">
          <div className="eyebrow">Demo accounts (synthetic) · password Demo@1234</div>
          {DEMO_ACCOUNTS.map(([addr, label]) => (
            <button type="button" key={addr} className={`chip ${email === addr ? "on" : ""}`}
                    onClick={() => { setEmail(addr); setPassword("Demo@1234"); }}>
              {label}
            </button>
          ))}
        </div>
      </form>
    </div>
  );
}
