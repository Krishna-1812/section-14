import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/anek-latin/standard.css";
import "@fontsource-variable/anek-devanagari/standard.css";
import "@fontsource/laila/500.css";
import "@fontsource/laila/600.css";
import "@fontsource/tiro-devanagari-hindi/400.css";
import "./styles.css";
import { api, here } from "./api";
import { ToastHost } from "./ui";
import { Login, Setup } from "./Login";
import { DeskPage } from "./Desk";
import { MatterPage } from "./Matter";
import { SettingsPage } from "./Settings";

type Me = { user: { email: string; name: string } | null; demo: boolean; setup?: Setup | null; app?: string };

function App() {
  const [me, setMe] = useState<Me | null>(null);
  const [path, setPath] = useState(here());
  const load = () => api<Me>("/me").then(setMe).catch(() => setTimeout(load, 4000));
  useEffect(() => {
    load();
    const pop = () => setPath(here());
    const out = () => setMe((m) => (m ? { ...m, user: null } : m));
    addEventListener("popstate", pop);
    addEventListener("signed-out", out);
    return () => { removeEventListener("popstate", pop); removeEventListener("signed-out", out); };
  }, []);
  if (!me) return <div className="boot" />;
  if (!me.user) return <Login demo={me.demo} setup={me.setup} app={me.app} onIn={load} />;
  const m = path.match(/^\/matter\/([0-9a-f]+)$/);
  return (
    <>
      {me.demo && <div className="demo-bar">Demo. Every person, paper and amount here is made up.</div>}
      {m ? <MatterPage key={m[1]} id={m[1]} /> : path === "/settings" ? <SettingsPage demo={me.demo} /> : <DeskPage />}
    </>
  );
}

createRoot(document.getElementById("root")!).render(<StrictMode><ToastHost><App /></ToastHost></StrictMode>);
