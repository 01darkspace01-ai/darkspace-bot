import {
  AlertTriangle,
  ArrowRight,
  Ban,
  Building2,
  CalendarDays,
  CircleCheck,
  ClipboardList,
  FileText,
  HandCoins,
  KeyRound,
  LineChart,
  RotateCcw,
  Search,
  Settings,
  Store,
  UserPlus,
  Wallet,
} from "lucide-react";
import { useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, type AccessRequest, type AttentionItem, type Company, type CompanyDetail, type Dashboard, type Payment } from "../api";
import { useApp } from "../app";
import { CalendarView } from "../components/CalendarView";
import { CredentialsFields, CredentialsNote, credentialsValid, randomPassword, suggestLogin } from "../components/Credentials";
import { IncomeChart } from "../components/Chart";
import { Layout } from "../components/Layout";
import { OrderRow } from "../components/OrderRow";
import { Async, Badge, Button, Card, Empty, Field, Files, Money, Row, Section, Segmented, Sheet, useAction, useLoad } from "../components/ui";
import { fmtDate, fmtDateTime, money } from "../format";
import { confirmDialog } from "../tg";
import { ReceiptRow } from "./Orders";

// ---- dashboard ------------------------------------------------------------------------

export function DashboardPage() {
  const { t } = useApp();
  const nav = useNavigate();
  const [year, setYear] = useState(new Date().getFullYear());
  const state = useLoad<Dashboard>(`/api/dashboard?year=${year}`);

  return (
    <Layout title={t("nav.dashboard")}>
      <Async state={state}>
        {(d) => (
          <>
            <div className="stats">
              <Stat icon={<Building2 size={22} />} label={t("dash.active_companies")} value={String(d.active_companies)} onClick={() => nav("/companies")} />
              <Stat icon={<Wallet size={22} />} tone="danger" label={t("dash.total_debt")} value={<Money value={d.total_debt} />} />
              <Stat icon={<HandCoins size={22} />} tone="success" label={t("dash.received_month")} value={<Money value={d.received_month} />} />
              <Stat icon={<AlertTriangle size={22} />} tone="warning" label={t("dash.attention")} value={String(d.attention_count)} />
            </div>

            <div className="grid-2">
              <Section title={t("dash.attention")} icon={<AlertTriangle size={18} className="text-warning" />}>
                {d.attention.length ? (
                  <Card className="list">
                    {d.attention.slice(0, 8).map((a) => (
                      <AttentionRow key={`${a.type}-${a.id}`} item={a} />
                    ))}
                  </Card>
                ) : (
                  <Empty text={t("dash.no_attention")} icon={<CircleCheck size={22} className="text-success" />} />
                )}
              </Section>

              <Section
                title={t("dash.income")}
                icon={<LineChart size={18} className="text-primary" />}
                action={
                  <select className="input select select-sm" value={year} onChange={(e) => setYear(Number(e.target.value))}>
                    {[0, 1, 2].map((i) => {
                      const y = new Date().getFullYear() - i;
                      return (
                        <option key={y} value={y}>
                          {t("dash.year", { year: y })}
                        </option>
                      );
                    })}
                  </select>
                }
              >
                <Card>
                  <IncomeChart values={d.monthly_income} />
                </Card>
              </Section>

              <Section
                title={t("dash.recent")}
                icon={<ClipboardList size={18} className="text-primary" />}
                action={
                  <a className="link small" onClick={() => nav("/orders")}>
                    {t("common.all")} <ArrowRight size={14} />
                  </a>
                }
              >
                {d.recent_orders.length ? (
                  <Card className="list">
                    {d.recent_orders.map((o) => (
                      <OrderRow key={o.id} order={o} showCompany />
                    ))}
                  </Card>
                ) : (
                  <Empty text={t("orders.empty")} />
                )}
              </Section>

              <Section title={t("dash.top_debtors")} icon={<Wallet size={18} className="text-danger" />}>
                {d.top_debtors.length ? (
                  <Card className="list">
                    {d.top_debtors.map((x, i) => (
                      <Row key={x.company_id} onClick={() => nav(`/companies/${x.company_id}`)}>
                        <span className="rank">{i + 1}</span>
                        <span className="grow strong ellipsis">{x.company}</span>
                        <strong className="text-danger">{money(x.debt, t)}</strong>
                      </Row>
                    ))}
                  </Card>
                ) : (
                  <Empty text={t("dash.no_debtors")} />
                )}
              </Section>
            </div>
          </>
        )}
      </Async>
    </Layout>
  );
}

function Stat({ icon, label, value, tone = "primary", onClick }: { icon: React.ReactNode; label: string; value: React.ReactNode; tone?: string; onClick?: () => void }) {
  return (
    <Card className="stat" onClick={onClick}>
      <span className={`stat-icon tone-${tone}`}>{icon}</span>
      <div className="min0">
        <div className="stat-label">{label}</div>
        <div className={`stat-value text-${tone === "primary" ? "default" : tone}`}>{value}</div>
      </div>
    </Card>
  );
}

function AttentionRow({ item }: { item: AttentionItem }) {
  const { t, orderTitle } = useApp();
  const nav = useNavigate();
  const go = () => {
    if (item.type === "access_request") nav("/requests");
    else if (item.type === "receipt") nav("/receipts");
    else nav(`/orders/${item.order_id}`);
  };
  const tone = {
    access_request: "purple",
    receipt: "info",
    new_order: "warning",
    not_done: "warning",
    negotiation: "warning",
    shop_order: "primary",
  }[item.type] as "purple" | "info" | "warning" | "primary";
  const detail =
    item.type === "access_request"
      ? ""
      : item.type === "receipt"
        ? money(item.amount, t)
        : item.type === "negotiation"
          ? `${orderTitle(item)} · ${money(item.amount, t)}`
          : orderTitle(item);
  return (
    <Row onClick={go}>
      <div className="grow min0">
        <div className="strong ellipsis">{item.company}</div>
        <div className="small muted ellipsis">{[detail, item.at ? fmtDateTime(item.at) : ""].filter(Boolean).join(" · ")}</div>
      </div>
      <Badge tone={tone}>{t(`att.${item.type}`)}</Badge>
    </Row>
  );
}

// ---- companies -----------------------------------------------------------------------

type CompanyFilter = "all" | "active" | "terminated" | "debt";

export function CompaniesPage() {
  const { t } = useApp();
  const nav = useNavigate();
  const state = useLoad<Company[]>("/api/companies");
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<CompanyFilter>("all");

  const list = useMemo(() => {
    const s = q.trim().toLowerCase();
    return (state.data || []).filter((c) => {
      if (filter === "active" && c.status !== "active") return false;
      if (filter === "terminated" && c.status !== "terminated") return false;
      if (filter === "debt" && c.balance.debt <= 0) return false;
      return !s || c.name.toLowerCase().includes(s) || c.inn.includes(s);
    });
  }, [state.data, q, filter]);

  return (
    <Layout title={t("nav.companies")}>
      <div className="toolbar">
        <div className="search">
          <Search size={18} />
          <input className="input" placeholder={t("companies.search")} value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <div className="chips">
          {(["all", "active", "terminated", "debt"] as CompanyFilter[]).map((f) => (
            <button key={f} className={`chip ${filter === f ? "active" : ""}`} onClick={() => setFilter(f)}>
              {f === "all" ? t("common.all") : t(`companies.f.${f}`)}
            </button>
          ))}
        </div>
      </div>
      <Async state={state}>
        {() =>
          list.length ? (
            <Card className="list">
              {list.map((c) => (
                <Row key={c.id} onClick={() => nav(`/companies/${c.id}`)}>
                  <span className={`row-icon ${c.status === "terminated" ? "row-icon-muted" : ""}`}>
                    <Building2 size={20} />
                  </span>
                  <div className="grow min0">
                    <div className="strong ellipsis">
                      {c.name}
                      {c.attention > 0 && <span className="count count-inline">{c.attention}</span>}
                    </div>
                    <div className="small muted ellipsis">
                      {c.inn} · {t("companies.since", { date: fmtDate(c.connected_at) })}
                    </div>
                    <div className="badges">
                      <CompanyStatusBadge status={c.status} />
                    </div>
                  </div>
                  {c.balance.debt > 0 && <strong className="text-danger row-amount">{money(c.balance.debt, t)}</strong>}
                </Row>
              ))}
            </Card>
          ) : (
            <Empty text={t("companies.empty")} />
          )
        }
      </Async>
    </Layout>
  );
}

function CompanyStatusBadge({ status }: { status: "active" | "terminated" }) {
  const { t } = useApp();
  return (
    <Badge tone={status === "active" ? "success" : "neutral"}>
      {status === "active" ? <CircleCheck size={12} /> : <Ban size={12} />} {t(`company.status.${status}`)}
    </Badge>
  );
}

type CompanyTab = "orders" | "payments" | "calendar" | "info";

export function CompanyPage() {
  const { id } = useParams();
  const { t } = useApp();
  const state = useLoad<CompanyDetail>(`/api/companies/${id}`);
  const [tab, setTab] = useState<CompanyTab>("orders");
  const [sheet, setSheet] = useState<null | "terminate" | "restore" | "creds">(null);
  const [credentials, setCredentials] = useState<{ login: string; password: string } | null>(null);

  return (
    <Layout title={state.data?.name || t("nav.companies")}>
      <Async state={state}>
        {(c) => (
          <>
            <Card className="company-head">
              <div className="company-title">
                <span className="row-icon">
                  <Building2 size={22} />
                </span>
                <div className="grow min0">
                  <div className="strong">{c.name}</div>
                  <div className="small muted">
                    {t("company.inn")}: {c.inn} · {t("company.connected")}: {fmtDate(c.connected_at)}
                  </div>
                </div>
                <CompanyStatusBadge status={c.status} />
              </div>
              <div className="money-row">
                <div>
                  <div className="small muted">{t("balance.ordered")}</div>
                  <strong>{money(c.balance.ordered, t)}</strong>
                </div>
                <div>
                  <div className="small muted">{t("balance.paid")}</div>
                  <strong className="text-success">{money(c.balance.paid, t)}</strong>
                </div>
                <div>
                  <div className="small muted">{c.balance.overpaid ? t("balance.overpaid") : t("balance.debt")}</div>
                  <strong className={c.balance.debt ? "text-danger" : "text-success"}>
                    {money(c.balance.overpaid || c.balance.debt, t)}
                  </strong>
                </div>
              </div>
              {c.status === "terminated" && (
                <div className="note note-neutral">
                  {t("company.terminated_at")}: {fmtDate(c.terminated_at)} · {t(`company.reason.${c.termination_reason || "other"}`)}
                  {c.termination_comment ? ` · ${c.termination_comment}` : ""}
                </div>
              )}
            </Card>

            {credentials && (
              <Card className="notice notice-success">
                <div>{t("company.new_credentials")}</div>
                <div className="kv">
                  <span>{t("company.login")}</span>
                  <code>{credentials.login}</code>
                </div>
                <div className="kv">
                  <span>{t("auth.password_field")}</span>
                  <code>{credentials.password}</code>
                </div>
              </Card>
            )}

            <Segmented
              value={tab}
              onChange={setTab}
              options={(["orders", "payments", "calendar", "info"] as CompanyTab[]).map((v) => ({ value: v, label: t(`company.tab.${v}`) }))}
            />

            <div className="tab-body">
              {tab === "orders" &&
                (c.orders.length ? (
                  <Card className="list">
                    {c.orders.map((o) => (
                      <OrderRow key={o.id} order={o} />
                    ))}
                  </Card>
                ) : (
                  <Empty text={t("orders.empty")} />
                ))}
              {tab === "payments" &&
                (c.payments.length ? (
                  <Card className="list">
                    {c.payments.map((p) => (
                      <ReceiptRow key={p.id} payment={p} onChanged={state.reload} showOrder />
                    ))}
                  </Card>
                ) : (
                  <Empty text={t("order.no_receipts")} />
                ))}
              {tab === "calendar" && <CalendarView companyId={c.id} />}
              {tab === "info" && (
                <Card>
                  <Info label={t("company.contact")} value={`${c.contact_name}${c.contact_position ? `, ${c.contact_position}` : ""}`} />
                  <Info label={t("company.phone")} value={c.phone} href={`tel:${c.phone}`} />
                  <Info label={t("company.sphere")} value={c.sphere} />
                  <Info label={t("company.address")} value={c.address} />
                  <Info label={t("company.login")} value={c.login || "—"} mono />
                  <div className="info-action">
                    <Button variant="secondary" className="btn-sm" icon={<KeyRound size={16} />} onClick={() => setSheet("creds")}>
                      {t("creds.edit_title")}
                    </Button>
                  </div>
                  <Info label={t("company.telegram")} value={c.telegram_linked ? t("company.telegram_linked") : t("company.telegram_not_linked")} />
                  {!!c.documents.length && (
                    <>
                      <div className="small muted mt">{t("company.documents")}</div>
                      <Files files={c.documents} />
                    </>
                  )}
                </Card>
              )}
            </div>

            <div className="danger-zone">
              {c.status === "active" ? (
                <Button variant="danger" block icon={<Ban size={18} />} onClick={() => setSheet("terminate")}>
                  {t("company.terminate")}
                </Button>
              ) : (
                <Button variant="primary" block icon={<RotateCcw size={18} />} onClick={() => setSheet("restore")}>
                  {t("company.restore")}
                </Button>
              )}
            </div>

            {sheet === "terminate" && (
              <TerminateSheet company={c} onClose={() => setSheet(null)} onDone={() => { setSheet(null); state.reload(); }} />
            )}
            {sheet === "creds" && (
              <CompanyCredentialsSheet
                company={c}
                onClose={() => setSheet(null)}
                onDone={(cred) => {
                  setSheet(null);
                  if (cred.password) setCredentials(cred);
                  state.reload();
                }}
              />
            )}
            {sheet === "restore" && (
              <RestoreSheet
                company={c}
                onClose={() => setSheet(null)}
                onDone={(cred) => {
                  setSheet(null);
                  setCredentials(cred);
                  state.reload();
                }}
              />
            )}
          </>
        )}
      </Async>
    </Layout>
  );
}

function Info({ label, value, href, mono }: { label: string; value: string; href?: string; mono?: boolean }) {
  return (
    <div className="kv info">
      <span className="muted">{label}</span>
      {href && value ? (
        <a className="link" href={href}>
          {value}
        </a>
      ) : mono ? (
        <code>{value}</code>
      ) : (
        <span className="right">{value || "—"}</span>
      )}
    </div>
  );
}

function TerminateSheet({ company, onClose, onDone }: { company: CompanyDetail; onClose(): void; onDone(): void }) {
  const { t } = useApp();
  const { busy, run } = useAction();
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10));
  const [reason, setReason] = useState("expired");
  const [comment, setComment] = useState("");
  return (
    <Sheet title={t("company.terminate")} onClose={onClose}>
      <div className="stack">
        <div className="note note-danger">{t("company.terminate_text", { name: company.name })}</div>
        <Field label={t("company.terminate_date")}>
          <input className="input" type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        </Field>
        <Field label={t("company.terminate_reason")}>
          <select className="input select" value={reason} onChange={(e) => setReason(e.target.value)}>
            {["expired", "debt", "agreement", "other"].map((r) => (
              <option key={r} value={r}>
                {t(`company.reason.${r}`)}
              </option>
            ))}
          </select>
        </Field>
        <Field label={t("company.comment")} hint={t("common.optional")}>
          <textarea className="input" rows={2} value={comment} onChange={(e) => setComment(e.target.value)} />
        </Field>
        <Button
          variant="danger"
          block
          loading={busy}
          onClick={async () => {
            if (!(await confirmDialog(t("company.terminate_text", { name: company.name })))) return;
            const ok = await run(
              () => api.post(`/api/companies/${company.id}/terminate`, { date: date ? `${date}T12:00:00+05:00` : null, reason, comment }),
              t("company.terminated_done"),
            );
            if (ok) onDone();
          }}
        >
          {t("company.terminate")}
        </Button>
      </div>
    </Sheet>
  );
}

function RestoreSheet({ company, onClose, onDone }: { company: CompanyDetail; onClose(): void; onDone(c: { login: string; password: string } | null): void }) {
  const { t } = useApp();
  const { busy, run } = useAction();
  const [mode, setMode] = useState<"old" | "new">(company.login ? "old" : "new");
  const [login, setLogin] = useState(company.login || suggestLogin(company.name));
  const [password, setPassword] = useState(() => randomPassword());
  const restore = async () => {
    const body = mode === "new" ? { new_credentials: true, login, password } : { new_credentials: false };
    const r = await run(
      () => api.post<{ login: string | null; password: string | null }>(`/api/companies/${company.id}/restore`, body),
      t("company.restored"),
    );
    if (r) onDone(r.login && r.password ? { login: r.login, password: r.password } : null);
  };
  return (
    <Sheet title={t("company.restore")} onClose={onClose}>
      <div className="stack">
        {company.login && (
          <Segmented
            value={mode}
            onChange={setMode}
            options={[
              { value: "old", label: t("company.restore_old") },
              { value: "new", label: t("company.restore_new") },
            ]}
          />
        )}
        {mode === "new" && <CredentialsFields login={login} password={password} onLogin={setLogin} onPassword={setPassword} />}
        <Button block loading={busy} disabled={mode === "new" && !credentialsValid(login, password)} onClick={restore}>
          {t("company.restore")}
        </Button>
      </div>
    </Sheet>
  );
}

function CompanyCredentialsSheet({ company, onClose, onDone }: { company: CompanyDetail; onClose(): void; onDone(c: { login: string; password: string }): void }) {
  const { t } = useApp();
  const { busy, run } = useAction();
  const [login, setLogin] = useState(company.login || "");
  const [password, setPassword] = useState("");
  const [unlink, setUnlink] = useState(false);
  return (
    <Sheet title={t("creds.edit_title")} onClose={onClose}>
      <div className="stack">
        <CredentialsFields login={login} password={password} onLogin={setLogin} onPassword={setPassword} passwordOptional />
        {company.telegram_linked && (
          <label className="check">
            <input type="checkbox" checked={unlink} onChange={(e) => setUnlink(e.target.checked)} />
            <span>{t("creds.unlink")}</span>
          </label>
        )}
        <Button
          block
          loading={busy}
          disabled={!credentialsValid(login, password, true)}
          onClick={async () => {
            const r = await run(
              () => api.post(`/api/companies/${company.id}/credentials`, { login, password: password || null, unlink }),
              t("creds.saved"),
            );
            if (r) onDone({ login, password });
          }}
        >
          {t("common.save")}
        </Button>
      </div>
    </Sheet>
  );
}

// ---- receipts queue ------------------------------------------------------------------

export function ReceiptsPage() {
  const { t } = useApp();
  const [status, setStatus] = useState<"pending" | "all">("pending");
  const state = useLoad<Payment[]>(`/api/payments?status=${status}`);
  return (
    <Layout title={t("nav.receipts")}>
      <Segmented
        value={status}
        onChange={setStatus}
        options={[
          { value: "pending", label: t("receipts.title") },
          { value: "all", label: t("receipts.history") },
        ]}
      />
      <div className="tab-body">
        <Async state={state}>
          {(list) =>
            list.length ? (
              <Card className="list">
                {list.map((p) => (
                  <ReceiptRow key={p.id} payment={p} onChanged={state.reload} showOrder />
                ))}
              </Card>
            ) : (
              <Empty text={t("receipts.empty")} icon={<CircleCheck size={22} className="text-success" />} />
            )
          }
        </Async>
      </div>
    </Layout>
  );
}

// ---- access requests -----------------------------------------------------------------

export function RequestsPage() {
  const { t } = useApp();
  const [status, setStatus] = useState<"pending" | "all">("pending");
  const state = useLoad<AccessRequest[]>(`/api/access-requests${status === "pending" ? "?status=pending" : ""}`);
  return (
    <Layout title={t("nav.requests")}>
      <Segmented
        value={status}
        onChange={setStatus}
        options={[
          { value: "pending", label: t("requests.title") },
          { value: "all", label: t("requests.processed") },
        ]}
      />
      <div className="tab-body stack">
        <Async state={state}>
          {(list) =>
            list.length ? (
              <>
                {list.map((r) => (
                  <RequestCard key={r.id} req={r} onChanged={state.reload} />
                ))}
              </>
            ) : (
              <Empty text={t("requests.empty")} icon={<UserPlus size={22} className="muted" />} />
            )
          }
        </Async>
      </div>
    </Layout>
  );
}

function RequestCard({ req: r, onChanged }: { req: AccessRequest; onChanged(): void }) {
  const { t } = useApp();
  const { busy, run } = useAction();
  const [rejecting, setRejecting] = useState(false);
  const [approving, setApproving] = useState(false);
  const [login, setLogin] = useState(() => suggestLogin(r.company_name));
  const [password, setPassword] = useState(() => randomPassword());
  const [reason, setReason] = useState("");
  const tone = r.status === "pending" ? "warning" : r.status === "approved" ? "success" : "neutral";
  return (
    <Card>
      <div className="company-title">
        <span className="row-icon">
          <Building2 size={20} />
        </span>
        <div className="grow min0">
          <div className="strong">{r.company_name}</div>
          <div className="small muted">{fmtDateTime(r.created_at)}</div>
        </div>
        <Badge tone={tone}>{r.status === "pending" ? t("work.review") : r.status === "approved" ? t("requests.approve") : t("requests.reject")}</Badge>
      </div>
      <Info label={t("company.inn")} value={r.inn} />
      <Info label={t("company.sphere")} value={r.sphere} />
      <Info label={t("company.address")} value={r.address} />
      <Info label={t("company.contact")} value={`${r.contact_name}${r.contact_position ? `, ${r.contact_position}` : ""}`} />
      <Info label={t("company.phone")} value={r.phone} href={`tel:${r.phone}`} />
      {r.reject_reason && <Info label={t("order.reject_reason")} value={r.reject_reason} />}
      {!!r.files.length && (
        <>
          <div className="small muted mt">
            <FileText size={14} /> {t("requests.documents")}
          </div>
          <Files files={r.files} />
        </>
      )}
      {r.status === "pending" && (
        <div className="actions">
          <Button
            variant="success"
            loading={busy}
            onClick={async () => {
              setApproving(true);
            }}
          >
            {t("requests.approve")}
          </Button>
          <Button variant="secondary" disabled={busy} onClick={() => setRejecting(true)}>
            {t("requests.reject")}
          </Button>
        </div>
      )}
      {approving && (
        <Sheet title={t("creds.approve_title", { company: r.company_name })} onClose={() => setApproving(false)}>
          <div className="stack">
            <CredentialsFields login={login} password={password} onLogin={setLogin} onPassword={setPassword} />
            <CredentialsNote />
            <Button
              variant="success"
              block
              loading={busy}
              disabled={!credentialsValid(login, password)}
              onClick={async () => {
                if (await run(() => api.post(`/api/access-requests/${r.id}/approve`, { login, password }), t("requests.approved"))) {
                  setApproving(false);
                  onChanged();
                }
              }}
            >
              {t("creds.approve_send")}
            </Button>
          </div>
        </Sheet>
      )}
      {rejecting && (
        <Sheet title={t("requests.reject")} onClose={() => setRejecting(false)}>
          <div className="stack">
            <textarea className="input" rows={3} placeholder={t("requests.reason_ph")} value={reason} onChange={(e) => setReason(e.target.value)} />
            <Button
              variant="danger"
              block
              loading={busy}
              disabled={!reason.trim()}
              onClick={async () => {
                if (await run(() => api.post(`/api/access-requests/${r.id}/reject`, { reason }), t("requests.rejected"))) {
                  setRejecting(false);
                  onChanged();
                }
              }}
            >
              {t("requests.reject")}
            </Button>
          </div>
        </Sheet>
      )}
    </Card>
  );
}

// ---- calendar & more -------------------------------------------------------------------

export function CalendarPage() {
  const { t, me } = useApp();
  const admin = me?.role === "main_admin";
  const companies = useLoad<Company[]>(admin ? "/api/companies" : null);
  const [companyId, setCompanyId] = useState("");
  return (
    <Layout title={t("nav.calendar")}>
      {admin && companies.data && (
        <div className="toolbar">
          <select className="input select" value={companyId} onChange={(e) => setCompanyId(e.target.value)}>
            <option value="">{t("cal.all_companies")}</option>
            {companies.data.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </div>
      )}
      <CalendarView companyId={companyId ? Number(companyId) : null} showCompany={admin && !companyId} />
    </Layout>
  );
}

export function MorePage() {
  const { t } = useApp();
  const nav = useNavigate();
  return (
    <Layout title={t("nav.more")}>
      <Card className="list">
        <Row onClick={() => nav("/requests")}>
          <UserPlus size={20} className="text-primary" />
          <span className="grow strong">{t("nav.requests")}</span>
        </Row>
        <Row onClick={() => nav("/shop")}>
          <Store size={20} className="text-primary" />
          <span className="grow strong">{t("nav.shop")}</span>
        </Row>
        <Row onClick={() => nav("/calendar")}>
          <CalendarDays size={20} className="text-primary" />
          <span className="grow strong">{t("nav.calendar")}</span>
        </Row>
        <Row onClick={() => nav("/settings")}>
          <Settings size={20} className="text-primary" />
          <span className="grow strong">{t("nav.settings")}</span>
        </Row>
      </Card>
    </Layout>
  );
}
