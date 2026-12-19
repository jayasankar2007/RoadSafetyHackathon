import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, setToken, setUnauthorizedHandler } from "./api";
import { load, save } from "./storage";

const AuthContext = createContext(null);

export const ROLE_HOME = {
  duty_doctor: "/doctor",
  neurosurgeon: "/specialist",
  receiving_hospital: "/hospital",
  district_coordinator: "/coordinator",
  admin: "/coordinator",
};

export function primaryRole(user) {
  const order = Object.keys(ROLE_HOME);
  return order.find((r) => user?.roles?.includes(r)) || null;
}

export function AuthProvider({ children }) {
  const [session, setSession] = useState(() => {
    const stored = load("ror.session");
    if (stored?.token) setToken(stored.token);
    return stored;
  });

  const logout = useCallback(() => {
    setToken(null);
    save("ror.session", null);
    setSession(null);
  }, []);

  useEffect(() => setUnauthorizedHandler(logout), [logout]);

  const login = async (email, password) => {
    const { data } = await api.post("/auth/login", { email, password });
    setToken(data.access_token);
    const next = { token: data.access_token, user: data.user };
    save("ror.session", next);
    setSession(next);
    return data.user;
  };

  return (
    <AuthContext.Provider value={{ user: session?.user || null, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
