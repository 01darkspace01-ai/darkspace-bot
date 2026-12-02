import { Code2, Network, PlusCircle, ShieldCheck, Sparkles, Wallet } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, type Balance, type Order, type Service } from "../api";
import { useApp } from "../app";
import { Layout } from "../components/Layout";
import { OrderRow } from "../components/OrderRow";
import { Async, Button, Card, Empty, Field, FilePicker, Section, Segmented, ServiceIcon, useAction, useLoad } from "../components/ui";
import { money } from "../format";

export function BalanceCard({ balance }: { balance: Balance }) {
  const { t } = useApp();
  return (
    <Card className="balance">
      <div className="balance-title">
        <Wallet size={20} />
        <strong>{t("balance.title")}</strong>
      </div>
      <div className="kv">
        <span>{t("balance.ordered")}</span>
        <strong>{money(balance.ordered, t)}</strong>
      </div>
      <div className="kv">
        <span>{t("balance.paid")}</span>
        <strong className="text-success">{money(balance.paid, t)}</strong>
      </div>
      {balance.pending > 0 && (
        <div className="kv">
          <span>{t("balance.pending")}</span>
          <strong className="text-warning">{money(balance.pending, t)}</strong>
        </div>
      )}
      {balance.overpaid > 0 ? (
        <div className="kv kv-hl kv-success">
          <span>{t("balance.overpaid")}</span>
          <strong>{money(balance.overpaid, t)}</strong>
        </div>
      ) : (
        <div className={`kv kv-hl ${balance.debt > 0 ? "kv-danger" : "kv-success"}`}>
          <span>{t("balance.debt")}</span>
          <strong>{money(balance.debt, t)}</strong>
        </div>
      )}
    </Card>
  );
}

export function CompanyHome() {
  const { t, me } = useApp();
  const nav = useNavigate();
  const state = useLoad<{ balance: Balance; active_orders: Order[] }>("/api/home");
  return (
    <Layout title={t("nav.home")}>
      <Card className="company-chip">
        <span className="row-icon">
          <ServiceIcon name="network" />
        </span>
        <div>
          <div className="strong">{me?.company?.name}</div>
          <div className="small muted">{t("common.company_admin")}</div>
        </div>
      </Card>
      <Async state={state}>
        {(data) => (
          <div className="grid-2">
            <div>
              <BalanceCard balance={data.balance} />
              <Button block className="big-cta" icon={<PlusCircle size={20} />} onClick={() => nav("/services")}>
                {t("home.order_service")}
              </Button>
            </div>
            <Section title={`${t("home.active_orders")} (${data.active_orders.length})`}>
              {data.active_orders.length ? (
                <Card className="list">
                  {data.active_orders.map((o) => (
                    <OrderRow key={o.id} order={o} />
                  ))}
                </Card>
              ) : (
                <Empty text={t("home.no_active")} />
              )}
            </Section>
          </div>
        )}
      </Async>
    </Layout>
  );
}

const GROUP_ICON = { dev: Code2, network: Network, security: ShieldCheck, other: Sparkles };

export function ServicesPage() {
  const { t, lang, services } = useApp();
  const nav = useNavigate();
  const groups = (["dev", "network", "security", "other"] as const).map((g) => ({
    g,
    items: services.filter((s) => s.group === g),
  }));
  return (
    <Layout title={t("nav.services")}>
      {groups.map(({ g, items }) => {
        const Icon = GROUP_ICON[g];
        return (
          <Section key={g} title={t(`group.${g}`)} icon={<Icon size={18} className="text-primary" />}>
            <Card className="list">
              {items.map((s) => (
                <div key={s.id} className="row row-click service-row" onClick={() => nav(`/order/${s.id}`)} role="button">
                  <span className="service-icon">
                    <ServiceIcon name={s.icon} size={22} />
                  </span>
                  <div className="grow min0">
                    <div className="strong">{s.name[lang]}</div>
                    <div className="small muted">{s.description[lang]}</div>
                  </div>
                  <span className="btn btn-primary btn-sm">{t("services.order")}</span>
                </div>
              ))}
            </Card>
          </Section>
        );
      })}
    </Layout>
  );
}

export function NewOrder() {
  const { id } = useParams();
  const { t, lang, services } = useApp();
  const nav = useNavigate();
  const { busy, run } = useAction();
  const service: Service | undefined = services.find((s) => s.id === Number(id));
  const [description, setDescription] = useState("");
  const [urgency, setUrgency] = useState<"normal" | "urgent">("normal");
  const [files, setFiles] = useState<File[]>([]);

  if (!service) return <Layout title={t("order.new_title")}><Empty text={t("error.not_found")} /></Layout>;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const form = new FormData();
    form.append("service_id", String(service.id));
    form.append("description", description);
    form.append("urgency", urgency);
    files.forEach((f) => form.append("files", f));
    const order = await run(() => api.form<Order>("/api/orders", form), t("order.created"));
    if (order) nav(`/orders/${order.id}`, { replace: true });
  };

  return (
    <Layout title={t("order.new_title")}>
      <form className="narrow stack" onSubmit={submit}>
        <Card className="service service-static">
          <span className="service-icon">
            <ServiceIcon name={service.icon} size={24} />
          </span>
          <div>
            <div className="strong">{service.name[lang]}</div>
            <div className="small muted">{service.description[lang]}</div>
          </div>
        </Card>
        <Field label={t("order.description")} required>
          <textarea
            className="input"
            rows={5}
            maxLength={5000}
            placeholder={t("order.description_ph")}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </Field>
        <Field label={t("order.files")} hint={t("common.optional")}>
          <FilePicker files={files} onChange={setFiles} />
        </Field>
        <Field label={t("order.urgency")}>
          <Segmented
            value={urgency}
            onChange={setUrgency}
            options={[
              { value: "normal", label: t("urgency.normal") },
              { value: "urgent", label: `🔥 ${t("urgency.urgent")}` },
            ]}
          />
        </Field>
        <Button block type="submit" loading={busy} disabled={!description.trim()}>
          {t("order.submit")}
        </Button>
      </form>
    </Layout>
  );
}
