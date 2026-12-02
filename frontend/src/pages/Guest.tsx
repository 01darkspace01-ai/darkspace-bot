import { CalendarDays, ClipboardList, Clock, KeyRound, Lock, ShieldX, UserPlus, Wallet } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { useApp } from "../app";
import { Bare } from "../components/Layout";
import { LogoMark } from "../components/Logo";
import { Button, Card, Field, FilePicker, OrbitArt, useAction } from "../components/ui";
import { LanguageSwitch } from "./Settings";

export function Welcome() {
  const { t, me } = useApp();
  const nav = useNavigate();
  const req = me?.pending_request;

  if (req?.status === "pending") {
    return (
      <Bare>
        <div className="hero">
          <span className="hero-icon tone-warning">
            <Clock size={30} />
          </span>
          <h2>{t("auth.pending_title")}</h2>
          <p className="muted">{t("auth.pending_text", { company: req.company_name })}</p>
        </div>
        <LanguageSwitch />
      </Bare>
    );
  }

  return (
    <Bare>
      <div className="welcome-hero">
        <OrbitArt />
        <span className="welcome-mark">
          <LogoMark size={44} />
        </span>
        <h2>{t("auth.welcome_title")}</h2>
        <p>{t("auth.welcome_text")}</p>
      </div>
      <ul className="features">
        <li>
          <span className="feature-icon"><ClipboardList size={18} /></span>
          {t("auth.f1")}
        </li>
        <li>
          <span className="feature-icon"><Wallet size={18} /></span>
          {t("auth.f2")}
        </li>
        <li>
          <span className="feature-icon"><CalendarDays size={18} /></span>
          {t("auth.f3")}
        </li>
      </ul>
      {req?.status === "rejected" && (
        <Card className="notice notice-neutral">
          <strong>{t("auth.rejected_title")}</strong>
          <p>{t("auth.rejected_text", { reason: req.reject_reason || "—" })}</p>
        </Card>
      )}
      <div className="stack">
        <Button block icon={<KeyRound size={18} />} onClick={() => nav("/login")}>
          {t("auth.login")}
        </Button>
        <Button block variant="secondary" icon={<UserPlus size={18} />} onClick={() => nav("/request")}>
          {req?.status === "rejected" ? t("auth.request_again") : t("auth.request_access")}
        </Button>
      </div>
      <LanguageSwitch />
    </Bare>
  );
}

export function Login() {
  const { t, reload } = useApp();
  const nav = useNavigate();
  const { busy, run } = useAction();
  const [login, setLogin] = useState("");
  const [password, setPassword] = useState("");

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const ok = await run(() => api.post("/api/auth/login", { login, password }));
    if (ok) {
      await reload();
      nav("/", { replace: true });
    }
  };

  return (
    <Bare>
      <h2 className="form-title">{t("auth.login_title")}</h2>
      <form className="stack" onSubmit={submit}>
        <Field label={t("auth.login_field")}>
          <input className="input" autoCapitalize="none" autoComplete="username" value={login} onChange={(e) => setLogin(e.target.value)} />
        </Field>
        <Field label={t("auth.password_field")}>
          <input className="input" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <Button block loading={busy} disabled={!login || !password} type="submit">
          {t("auth.login_submit")}
        </Button>
        <Button block type="button" variant="ghost" onClick={() => nav(-1)}>
          {t("common.cancel")}
        </Button>
      </form>
    </Bare>
  );
}

const REQUEST_FIELDS = [
  ["company_name", true],
  ["inn", true],
  ["sphere", false],
  ["address", false],
  ["contact_name", true],
  ["contact_position", false],
  ["phone", true],
] as const;

export function RequestAccess() {
  const { t, reload } = useApp();
  const nav = useNavigate();
  const { busy, run } = useAction();
  const [values, setValues] = useState<Record<string, string>>({});
  const [files, setFiles] = useState<File[]>([]);
  const valid = REQUEST_FIELDS.every(([k, req]) => !req || (values[k] || "").trim());

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const form = new FormData();
    for (const [k] of REQUEST_FIELDS) form.append(k, values[k] || "");
    files.forEach((f) => form.append("files", f));
    const ok = await run(() => api.form("/api/access-requests", form));
    if (ok) {
      await reload();
      nav("/", { replace: true });
    }
  };

  return (
    <Bare>
      <h2 className="form-title">{t("auth.request_title")}</h2>
      <form className="stack" onSubmit={submit}>
        {REQUEST_FIELDS.map(([k, req]) => (
          <Field key={k} label={t(`auth.f.${k}`)} required={req}>
            <input
              className="input"
              inputMode={k === "phone" ? "tel" : k === "inn" ? "numeric" : undefined}
              placeholder={k === "sphere" ? t("auth.f.sphere_ph") : k === "phone" ? "+998 __ ___ __ __" : undefined}
              value={values[k] || ""}
              maxLength={k === "address" ? 500 : 255}
              onChange={(e) => setValues({ ...values, [k]: e.target.value })}
            />
          </Field>
        ))}
        <Field label={t("auth.f.documents")} hint={t("common.optional")}>
          <FilePicker files={files} onChange={setFiles} />
        </Field>
        <Button block loading={busy} disabled={!valid} type="submit">
          {t("auth.request_submit")}
        </Button>
      </form>
    </Bare>
  );
}

export function Blocked() {
  const { t } = useApp();
  return (
    <Bare>
      <div className="hero">
        <span className="hero-icon tone-danger">
          <ShieldX size={30} />
        </span>
        <h2>{t("auth.blocked_title")}</h2>
        <p className="muted">{t("auth.blocked_text")}</p>
      </div>
      <LanguageSwitch />
    </Bare>
  );
}

export function OutsideTelegram({ error, retry }: { error: string | null; retry(): void }) {
  // Rendered before the app context has data, so texts are static (3 languages).
  return (
    <div className="bare">
      <main className="bare-content">
        <div className="hero">
          <span className="hero-mark">
            <LogoMark size={56} />
          </span>
          {error ? (
            <>
              <span className="hero-icon tone-neutral">
                <Lock size={26} />
              </span>
              <p className="muted">
                Ilovani DarkSpace Telegram-boti orqali oching.
                <br />
                Откройте приложение через Telegram-бота DarkSpace.
                <br />
                Open the app from the DarkSpace Telegram bot.
              </p>
              <button className="btn btn-secondary" onClick={retry}>
                ↻
              </button>
            </>
          ) : (
            <div className="spinner-lg" />
          )}
        </div>
      </main>
    </div>
  );
}
