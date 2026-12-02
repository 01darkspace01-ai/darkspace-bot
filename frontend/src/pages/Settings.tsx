import { Globe, Info, Palette, UserRound } from "lucide-react";
import type { Lang, Theme } from "../api";
import { useApp } from "../app";
import { Layout } from "../components/Layout";
import { Card, Section, Segmented } from "../components/ui";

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
  const { t, lang, setLang, theme, setTheme, me } = useApp();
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
        <p className="about muted small">
          <Info size={14} /> {t("settings.about")}
        </p>
      </div>
    </Layout>
  );
}
