import { createContext, useContext, useState } from "react";
import { load, save } from "./storage";

// Key screen labels in English and Tamil. Anything missing falls back to
// English. Tamil wording should be checked by a native speaker.
const STRINGS = {
  en: {
    signIn: "Sign in", signOut: "Sign out", email: "Email", password: "Password",
    newCase: "New head-injury case", cases: "Cases", getDecision: "Save and get decision",
    eye: "Eye opening", verbal: "Verbal response", motor: "Motor response",
    pupils: "Pupils", vitals: "Vital signs", ct: "CT scan", riskFactors: "Risk factors",
    retain: "Retain here", transfer: "Transfer", sendResource: "Send resource",
    alertSpecialist: "Alert neurosurgeon", timeline: "Timeline",
    incoming: "Incoming patients", accept: "Accept", decline: "Decline",
    myRequests: "Specialist requests", capacity: "Hospital capacity",
    decisionSupport: "Decision support only. The treating doctor decides.",
    patient: "Patient", available: "Available", busy: "Busy",
  },
  ta: {
    signIn: "உள்நுழைக", signOut: "வெளியேறு", email: "மின்னஞ்சல்", password: "கடவுச்சொல்",
    newCase: "புதிய தலைக்காய நோயாளி", cases: "நோயாளிகள்", getDecision: "சேமித்து முடிவைப் பெறுக",
    eye: "கண் திறப்பு", verbal: "பேச்சு பதில்", motor: "இயக்க பதில்",
    pupils: "கண்மணிகள்", vitals: "உயிர் அறிகுறிகள்", ct: "சிடி ஸ்கேன்", riskFactors: "ஆபத்துக் காரணிகள்",
    retain: "இங்கேயே சிகிச்சை", transfer: "மாற்றி அனுப்பு", sendResource: "வளங்களை அனுப்பு",
    alertSpecialist: "நரம்பியல் அறுவை நிபுணருக்கு அறிவி", timeline: "காலவரிசை",
    incoming: "வரவிருக்கும் நோயாளிகள்", accept: "ஏற்கவும்", decline: "நிராகரிக்கவும்",
    myRequests: "நிபுணர் கோரிக்கைகள்", capacity: "மருத்துவமனை வசதிகள்",
    decisionSupport: "முடிவு ஆதரவு மட்டுமே. சிகிச்சையளிக்கும் மருத்துவரே முடிவு செய்வார்.",
    patient: "நோயாளி", available: "கிடைக்கிறேன்", busy: "பணியில் உள்ளேன்",
  },
};

const LangContext = createContext(null);

export function LangProvider({ children }) {
  const [lang, setLang] = useState(() => load("ror.lang", "en"));
  const toggle = () => {
    const next = lang === "en" ? "ta" : "en";
    save("ror.lang", next);
    setLang(next);
  };
  const t = (key) => STRINGS[lang][key] || STRINGS.en[key] || key;
  return (
    <LangContext.Provider value={{ lang, toggle, t }}>{children}</LangContext.Provider>
  );
}

export const useLang = () => useContext(LangContext);
