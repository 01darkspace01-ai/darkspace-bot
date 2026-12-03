import { Code2, Network, PlusCircle, ShieldCheck, Sparkles } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, type Balance, type Order, type Service } from "../api";
import { useApp } from "../app";
import { Layout } from "../components/Layout";
import { OrderRow } from "../components/OrderRow";
import { Async, Button, Card, Empty, Field, FilePicker, Money, Section, Segmented, ServiceIcon, useAction, useLoad } from "../components/ui";

export function BalanceCard({ balance }: { balance: Balance }) {
  const { t, me } = useApp();
  const paidPct = balance.ordered ? Math.min(100, Math.round((balance.paid / balance.ordered) * 100)) : 0;
  const over = balance.overpaid > 0;
  return (
    <section className="balance">
      <div className="balance-company">{me?.company?.name}</div>
      <div className="balance-label">{over ? t("balance.overpaid") : t("balance.debt")}</div>
      <div className={`balance-amount ${!over && balance.debt > 0 ? "text-danger" : "text-success"}`}>
        <Money value={over ? balance.overpaid : balance.debt} />
      </div>
      <div className="progress">
        <div style={{ width: `${paidPct}%` }} />
      </div>
      <div className="balance-split">
        <div>
          <span>{t("balance.ordered")}</span>
          <Money value={balance.ordered} />
        </div>
        <div>
          <span>{t("balance.paid")}</span>
          <Money value={balance.paid} />
        </div>
        {balance.pending > 0 && (
          <div>
            <span>{t("balance.pending")}</span>
            <Money value={balance.pending} />
          </div>
        )}
      </div>
    </section>
  );
}

export function CompanyHome() {
  const { t } = useApp();
  const nav = useNavigate();
  const state = useLoad<{ balance: Balance; active_orders: Order[] }>("/api/home");
  return (
    <Layout title={t("nav.home")}>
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
