import { useState } from "react";
import { Link } from "react-router-dom";
import { EChart } from "../components/EChart";
import { Card, ErrorBox, Kpi, Loading, PageHeader, Select } from "../components/ui";
import { qs, useApi } from "../lib/api";
import { fmtMonth, fmtNum } from "../lib/format";
import type { Intervention, Meta } from "../lib/types";

interface Resp {
  control: { n: number; delta_risk_6m: number; velocity_after_6m: number; velocity_before: number };
  effectiveness: { action_type: string; label: string; n: number; improved_pct: number; worsened_pct: number; mean_delta_risk: number; mean_excess_vs_control: number }[];
  outcomes: Record<string, number>;
  n_evaluated: number;
  items: Intervention[];
  caveat: string;
}

export default function InterventionsPage() {
  const [source, setSource] = useState("");
  const meta = useApi<Meta>("/meta");
  const { data, isLoading, error } = useApi<Resp>(`/interventions${qs({ source, limit: 400 })}`);
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorBox error={error} />;
  const eff = data.effectiveness;
  const tone = (o: string) => o === "Improved" ? "text-green-700" : o === "Worsened" ? "text-red-700" : o.startsWith("Pending") ? "text-blue-700" : "text-slate-600";

  return (
    <>
      <PageHeader title="Closed-loop intervention intelligence"
        subtitle="Every administrative action is recorded with the risk at the time; PRISM then monitors what happened next and compares it with similar situations where no action was taken." />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Kpi label="Actions evaluated" value={data.n_evaluated} hint={`${data.outcomes["Pending (awaiting post-action data)"] ?? 0} awaiting post-action data`} />
        <Kpi label="Improved" tone="green" value={data.outcomes.Improved ?? 0} hint="risk fell ≥5 pts beyond control, or pace recovered" />
        <Kpi label="Worsened" tone="red" value={data.outcomes.Worsened ?? 0} />
        <Kpi label="Control baseline" value={`${fmtNum(data.control.delta_risk_6m)} pts`} hint={`avg 6-month risk change without action (n=${data.control.n})`} />
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card title="Effectiveness by action type" subtitle={data.caveat}>
          <EChart height={280} option={{
            tooltip: { trigger: "axis" }, legend: { top: 0 }, grid: { left: 200, right: 30, top: 30, bottom: 20 },
            xAxis: { type: "value", max: 100, axisLabel: { formatter: "{value}%" }, splitLine: { lineStyle: { color: "#f1f5f9" } } },
            yAxis: { type: "category", inverse: true, data: eff.map((e) => `${e.label} (n=${e.n})`) },
            series: [
              { name: "Improved", type: "bar", stack: "o", data: eff.map((e) => e.improved_pct), itemStyle: { color: "#16a34a" } },
              { name: "No material change", type: "bar", stack: "o", data: eff.map((e) => +(100 - e.improved_pct - e.worsened_pct).toFixed(1)), itemStyle: { color: "#cbd5e1" } },
              { name: "Worsened", type: "bar", stack: "o", data: eff.map((e) => e.worsened_pct), itemStyle: { color: "#dc2626" } },
            ],
          }} />
        </Card>
        <Card title="Risk change beyond control" subtitle="Mean 6-month change in composite risk after the action minus the control baseline (negative = better than no action)">
          <EChart height={280} option={{
            tooltip: {}, grid: { left: 200, right: 40, top: 10, bottom: 20 },
            xAxis: { type: "value", splitLine: { lineStyle: { color: "#f1f5f9" } } },
            yAxis: { type: "category", inverse: true, data: eff.map((e) => e.label) },
            series: [{ type: "bar", barWidth: 14, label: { show: true, position: "right", formatter: (p: { value: number }) => p.value.toFixed(1) },
              data: eff.map((e) => ({ value: e.mean_excess_vs_control, itemStyle: { color: e.mean_excess_vs_control <= 0 ? "#16a34a" : "#dc2626", borderRadius: 3 } })) }],
          }} />
        </Card>
      </div>
      <Card className="mt-4" title="Decision records" bodyClass="p-0"
        actions={<Select value={source} onChange={setSource} options={["historical", "user"]} placeholder="All sources" />}>
        <div className="max-h-[60vh] overflow-auto">
          <table className="tbl">
            <thead><tr><th>Month</th><th>Project</th><th>Action</th><th className="text-right">Risk before</th><th className="text-right">After 6m</th><th className="text-right">vs control</th><th>Bottleneck resolved</th><th>Outcome</th></tr></thead>
            <tbody>
              {data.items.length === 0 && (
                <tr><td colSpan={8} className="p-6 text-center text-slate-500">
                  No decisions recorded yet. Log an action from a project's <b>Decisions &amp; assistant</b> tab; PRISM then tracks its risk over the following months.
                </td></tr>
              )}
              {data.items.map((x) => (
                <tr key={x.id}>
                  <td className="whitespace-nowrap">{fmtMonth(x.intervention_month)}</td>
                  <td><Link to={`/projects/${x.project_id}`} className="font-medium text-brand-700 hover:underline">{x.project_name ?? x.project_id}</Link><div className="muted">{x.ministry}</div></td>
                  <td><div>{meta.data?.action_types[x.action_type] ?? x.action_type}</div><div className="muted max-w-xs">{x.description}</div></td>
                  <td className="text-right tabular-nums">{fmtNum(x.risk_before)}</td>
                  <td className="text-right tabular-nums">{fmtNum(x.risk_after_6m ?? null)}</td>
                  <td className="text-right tabular-nums">{x.excess_vs_control === null || x.excess_vs_control === undefined ? "–" : `${x.excess_vs_control > 0 ? "+" : ""}${fmtNum(x.excess_vs_control)}`}</td>
                  <td>{x.bottleneck_resolved_6m === null || x.bottleneck_resolved_6m === undefined ? "–" : x.bottleneck_resolved_6m ? "Yes" : "No"}</td>
                  <td className={`font-medium ${tone(x.outcome)}`}>{x.outcome}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </>
  );
}
