import { Eye, EyeOff, KeyRound, RefreshCw } from "lucide-react";
import { useState } from "react";
import { useApp } from "../app";
import { Field } from "./ui";

const TRANSLIT: Record<string, string> = {
  а: "a", б: "b", в: "v", г: "g", д: "d", е: "e", ё: "e", ж: "zh", з: "z", и: "i", й: "y", к: "k", л: "l", м: "m",
  н: "n", о: "o", п: "p", р: "r", с: "s", т: "t", у: "u", ф: "f", х: "h", ц: "ts", ч: "ch", ш: "sh", щ: "sch",
  ъ: "", ы: "y", ь: "", э: "e", ю: "yu", я: "ya", ў: "o", қ: "q", ғ: "g", ҳ: "h",
};

/** "ООО «Навои Текстиль»" -> "navoi.tekstil" (only a suggestion: the admin can type anything) */
export function suggestLogin(name: string): string {
  const clean = name
    .toLowerCase()
    .split("")
    .map((ch) => TRANSLIT[ch] ?? ch)
    .join("")
    .replace(/[^a-z0-9]+/g, ".")
    .replace(/^\.+|\.+$/g, "")
    .replace(/^(ooo|ao|chp|ip|mchj|llc|xk|ok)\./, "");
  return clean.slice(0, 32).replace(/\.+$/, "") || "company";
}

export function randomPassword(): string {
  const chars = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  const arr = new Uint32Array(10);
  crypto.getRandomValues(arr);
  return Array.from(arr, (n) => chars[n % chars.length]).join("");
}

export const LOGIN_RE = /^[a-z0-9][a-z0-9._-]{2,31}$/;

/** Login + password fields the main admin fills in for a company. */
export function CredentialsFields({
  login,
  password,
  onLogin,
  onPassword,
  passwordOptional,
}: {
  login: string;
  password: string;
  onLogin(v: string): void;
  onPassword(v: string): void;
  passwordOptional?: boolean;
}) {
  const { t } = useApp();
  const [show, setShow] = useState(true);
  const loginBad = login.length > 0 && !LOGIN_RE.test(login);
  return (
    <>
      <Field label={t("creds.login")} required hint={t("creds.login_hint")}>
        <input
          className="input"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          value={login}
          maxLength={32}
          onChange={(e) => onLogin(e.target.value.toLowerCase().replace(/\s+/g, ""))}
        />
      </Field>
      {loginBad && <div className="small text-danger">{t("err.login_format")}</div>}
      <Field label={passwordOptional ? t("creds.new_password") : t("creds.password")} required={!passwordOptional} hint={passwordOptional ? t("creds.keep_password") : undefined}>
        <div className="input-group">
          <input
            className="input"
            type={show ? "text" : "password"}
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            value={password}
            maxLength={128}
            onChange={(e) => onPassword(e.target.value)}
          />
          <button type="button" className="icon-btn" onClick={() => setShow((s) => !s)} aria-label="show">
            {show ? <EyeOff size={18} /> : <Eye size={18} />}
          </button>
          <button type="button" className="icon-btn" onClick={() => onPassword(randomPassword())} aria-label="generate" title={t("creds.generate")}>
            <RefreshCw size={18} />
          </button>
        </div>
      </Field>
      {password.length > 0 && password.length < 6 && <div className="small text-danger">{t("err.password_short")}</div>}
    </>
  );
}

export function credentialsValid(login: string, password: string, passwordOptional = false) {
  return LOGIN_RE.test(login) && (passwordOptional ? password.length === 0 || password.length >= 6 : password.length >= 6);
}

export function CredentialsNote() {
  const { t } = useApp();
  return (
    <p className="small muted creds-note">
      <KeyRound size={14} /> {t("creds.note")}
    </p>
  );
}
