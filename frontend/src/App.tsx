import { useEffect, useState } from "react";
import { api, hasToken, setToken } from "./api";
import Auth from "./Auth";
import type { User } from "./types";
import Workspace from "./Workspace";

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);

  const load = () =>
    api<User>("GET", "/api/auth/me")
      .then(setUser)
      .catch(() => { setToken(null); setUser(null); })
      .finally(() => setReady(true));

  useEffect(() => {
    if (hasToken()) load();
    else setReady(true);
  }, []);

  if (!ready) return <p className="boot">Загрузка…</p>;
  if (!user) return <Auth onDone={load} />;
  return <Workspace user={user} onLogout={() => setUser(null)} />;
}
