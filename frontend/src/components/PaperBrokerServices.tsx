import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { paperApi, type PaperBrokerService } from "@/lib/api";

export function PaperBrokerServices() {
  const { i18n } = useTranslation();
  const zh = i18n.language.startsWith("zh");
  const [services, setServices] = useState<PaperBrokerService[]>([]);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const rows = await paperApi.brokerServices();
        if (active) { setServices(rows); setError(""); }
      } catch (cause) {
        if (active) { setServices([]); setError((cause as Error).message); }
      }
    }
    void load();
    const interval = window.setInterval(() => void load(), 30_000);
    return () => { active = false; window.clearInterval(interval); };
  }, [refresh]);
  if (!services.length && !error) return null;
  return (
    <section className="space-y-4 rounded-2xl border border-border bg-card p-5" aria-label={zh ? "券商模拟服务" : "Broker paper services"}>
      <div className="flex items-center justify-between gap-3">
        <h2 className="font-semibold">{zh ? "券商模拟服务" : "Broker paper services"}</h2>
        <button type="button" className="rounded-lg border px-3 py-2 text-sm hover:bg-muted" onClick={() => setRefresh((v) => v + 1)}>
          {zh ? "刷新服务状态" : "Refresh service status"}
        </button>
      </div>
      {error ? <p role="alert" className="text-sm text-destructive">{error}</p> : services.map((service) => (
        <article key={service.id} className="space-y-3">
          <div className="flex flex-wrap items-center gap-3">
            <h3 className="font-medium">{service.label}</h3>
            <span className={`rounded-full px-2.5 py-1 text-xs ${service.alive ? "bg-green-500/10 text-green-600 dark:text-green-400" : "bg-muted text-muted-foreground"}`}>
              {service.alive ? (zh ? "运行中" : "Running") : (zh ? "已停止或状态过期" : "Stopped or stale")}
            </span>
          </div>
          <dl className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
            <div><dt className="text-muted-foreground">{zh ? "策略额度" : "Strategy allocation"}</dt><dd className="mt-1 font-medium">{service.capital_usd === null ? "—" : Number(service.capital_usd).toLocaleString(i18n.language)} USD</dd></div>
            <div><dt className="text-muted-foreground">{zh ? "策略订单 / 成交股数" : "Strategy orders / filled shares"}</dt><dd className="mt-1">{service.strategy_orders} / {service.strategy_fill_quantity ?? "—"}</dd></div>
            <div><dt className="text-muted-foreground">{zh ? "首次计划执行日" : "First execution session"}</dt><dd className="mt-1">{service.first_execution_session ?? "—"}</dd></div>
            <div><dt className="text-muted-foreground">{zh ? "模拟执行" : "Paper execution"}</dt><dd className="mt-1">{service.execution_enabled ? (zh ? "已启用" : "Enabled") : (zh ? "暂停" : "Paused")}</dd></div>
          </dl>
          <p className="text-sm text-muted-foreground">{service.phase === "WAIT_MONTH_END" ? (zh ? "等待月末信号。QUAL / MTUM 各50%，使用独立策略账本。" : "Waiting for the month-end signal. QUAL / MTUM 50% each, with an isolated strategy ledger.") : service.phase}</p>
          <p className="text-xs text-muted-foreground">{zh ? "长桥券商模拟成交；独立测试订单不计入策略收益。" : "Longbridge broker simulation; diagnostic orders are excluded from strategy performance."}</p>
        </article>
      ))}
    </section>
  );
}
