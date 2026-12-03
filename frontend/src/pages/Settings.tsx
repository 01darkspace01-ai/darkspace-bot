import { Globe, Info, KeyRound, LogOut, Palette, UserRound } from "lucide-react";
import { useState } from "react";
import { api, type Lang, type Theme } from "../api";
import { useApp } from "../app";
import { Layout } from "../components/Layout";
import { Button, Card, Field, Section, Segmented, Sheet, useAction } from "../components/ui";
import { confirmDialog } from "../tg";

const LANGS: { value: Lang; label: string }[] = [
  { value: "uz", label: "O'zbekcha" },
  { value: "ru", label: "Русский" },
  { value: "en", label: "English" },
];

export function LanguageSwitch() {
  const { lang, setLang } = useApp();
  return (
    <div className="lang-switch">
      <Segmented value={lang} options={LANGS} onChange={setLang} />
    </div>
  );
}

export function SettingsPage() {
  const { t, lang, setLang, theme, setTheme, me, reload } = useApp();
  const { busy, run } = useAction();
  const [sheet, setSheet] = useState(false);
  const themes: { value: Theme; label: string }[] = [
    { value: "light", label: t("settings.theme.light") },
    { value: "dark", label: t("settings.theme.dark") },
    { value: "auto", label: t("settings.theme.auto") },
  ];
  return (
    <Layout title={t("nav.settings")}>
      <div className="narrow">
        <Section title={t("settings.language")} icon={<Globe size={18} />}>
          <Segmented value={lang} options={LANGS} onChange={setLang} />
        </Section>
        <Section title={t("settings.theme")} icon={<Palette size={18} />}>
          <Segmented value={theme} options={themes} onChange={setTheme} />
        </Section>
        <Section title={t("settings.account")} icon={<UserRound size={18} />}>
          <Card>
            <div className="kv">
              <span className="muted">{me?.role === "main_admin" ? t("common.main_admin") : t("common.company_admin")}</span>
              <strong>{me?.company?.name || "DarkSpace"}</strong>
            </div>
            {me?.login && (
              <div className="kv">
                <span className="muted">{t("company.login")}</span>
                <code>{me.login}</code>
              </div>
            )}
            <div className="kv">
              <span className="muted">Telegram ID</span>
              <code>{me?.telegram_id}</code>
            </div>
          </Card>
        </Section>
        {me?.signed_in && (
          <div className="stack">
            <Button block variant="secondary" icon={<KeyRound size={18} />} onClick={() => setSheet(true)}>
              {t("creds.change_password")}
            </Button>
            <Button
              block
              variant="danger"
              icon={<LogOut size={18} />}
              loading={busy}
              onClick={async () => {
                if (!(await confirmDialog(t("creds.logout_confirm")))) return;
                if (await run(() => api.post("/api/auth/logout"))) await reload();
              }}
            >
              {t("creds.logout")}
            </Button>
          </div>
        )}
        {sheet && <PasswordSheet onClose={() => setSheet(false)} />}
        <p className="about muted small">
          <Info size={14} /> {t("settings.about")}
        </p>
      </div>
    </Layout>
  );
}

function PasswordSheet({ onClose }: { onClose(): void }) {
  const { t } = useApp();
  const { busy, run } = useAction();
  const [old, setOld] = useState("");
  const [next, setNext] = useState("");
  return (
    <Sheet title={t("creds.change_password")} onClose={onClose}>
      <div className="stack">
        <Field label={t("creds.current_password")}>
          <input className="input" type="password" autoComplete="current-password" value={old} onChange={(e) => setOld(e.target.value)} />
        </Field>
        <Field label={t("creds.new_password")} hint={t("creds.min6")}>
          <input className="input" type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} />
        </Field>
        <Button
          block
          loading={busy}
          disabled={!old || next.length < 6}
          onClick={async () => {
            if (await run(() => api.post("/api/auth/password", { old, new: next }), t("creds.password_changed"))) onClose();
          }}
        >
          {t("common.save")}
        </Button>
      </div>
    </Sheet>
  );
}
