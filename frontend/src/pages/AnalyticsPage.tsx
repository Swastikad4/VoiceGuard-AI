import { useEffect, useMemo, useState } from "react";
import { BarChart3, RefreshCw, ShieldCheck } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api/client";
import { SeverityBadge } from "../components/Badges";
import type { AuditListItem, OverviewMetrics } from "../types";

interface AnalyticsPageProps {
  onOpenCall: (callId: string) => void;
}

export function AnalyticsPage({ onOpenCall }: AnalyticsPageProps) {
  const [overview, setOverview] = useState<OverviewMetrics | null>(null);
  const [audits, setAudits] = useState<AuditListItem[]>([]);
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const [ov, au] = await Promise.all([
        api.getOverview(),
        api.listAudits({ limit: "300" }),
      ]);
      setOverview(ov);
      setAudits(au.items);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const agentStats = useMemo(() => {
    const map = new Map<
      string,
      { agent_id: string; calls: number; violations: number; critical: number; avgRisk: number }
    >();
    for (const a of audits) {
      const curr = map.get(a.agent_id) || {
        agent_id: a.agent_id,
        calls: 0,
        violations: 0,
        critical: 0,
        avgRisk: 0,
      };
      curr.calls += 1;
      curr.violations += a.violation_count;
      if (a.overall_risk_level === "CRITICAL") curr.critical += 1;
      curr.avgRisk += a.risk_score;
      map.set(a.agent_id, curr);
    }
    return Array.from(map.values())
      .map((item) => ({
        ...item,
        avgRisk: item.calls ? Number((item.avgRisk / item.calls).toFixed(1)) : 0,
        compliancePct: item.calls
          ? Math.max(0, Math.round(((item.calls - item.critical) / item.calls) * 100))
          : 100,
      }))
      .sort((a, b) => b.violations - a.violations);
  }, [audits]);

  if (loading && !overview) {
    return <div className="p-8 text-sm text-[#777D79]">Loading analytics...</div>;
  }

  if (!overview) return null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-[#17191A] tracking-tight">
            Analytics
          </h1>
          <p className="text-sm text-[#777D79] mt-0.5">
            Top policy violations, violation rate, agent compliance scores, and latency metrics
          </p>
        </div>
        <button
          onClick={load}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-white hover:bg-[#ECEFE9] border border-[#E7EAE6] text-xs font-medium text-[#17191A]"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Refresh
        </button>
      </div>

      {/* Detailed Secondary Metrics (moved off Dashboard) */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="vox-card p-5">
          <div className="text-xs font-medium text-[#777D79]">Violation Rate</div>
          <div className="mt-2 text-2xl font-semibold text-[#17191A]">
            {overview.kpis.violation_rate_pct}%
          </div>
        </div>
        <div className="vox-card-lime p-5">
          <div className="text-xs font-medium text-[#17191A]">Critical Violations</div>
          <div className="mt-2 text-2xl font-semibold text-[#17191A]">
            {overview.kpis.critical_violations}
          </div>
        </div>
        <div className="vox-card p-5">
          <div className="text-xs font-medium text-[#777D79]">Avg / P95 Eval Latency</div>
          <div className="mt-2 text-2xl font-semibold font-mono text-[#17191A]">
            {overview.kpis.avg_latency_ms} / {overview.kpis.p95_latency_ms} ms
          </div>
        </div>
        <div className="vox-card p-5">
          <div className="text-xs font-medium text-[#777D79]">Failed Evaluations</div>
          <div className="mt-2 text-2xl font-semibold text-[#17191A]">
            {overview.kpis.failed_evaluations}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Top Policy Violations */}
        <div className="vox-card p-6">
          <div className="flex items-center gap-2 mb-4">
            <BarChart3 className="w-4 h-4 text-[#17191A]" />
            <h2 className="text-base font-semibold text-[#17191A]">
              Top Policy Violations
            </h2>
          </div>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={overview.category_distribution}
                layout="vertical"
                margin={{ left: 10, right: 16 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#E7EAE6" horizontal={false} />
                <XAxis
                  type="number"
                  stroke="#777D79"
                  fontSize={11}
                  axisLine={false}
                  tickLine={false}
                />
                <YAxis
                  type="category"
                  dataKey="category"
                  stroke="#17191A"
                  fontSize={11}
                  width={175}
                  axisLine={false}
                  tickLine={false}
                  tickFormatter={(v: string) => v.replace(/_/g, " ")}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#FFFFFF",
                    borderColor: "#E7EAE6",
                    borderRadius: "14px",
                    fontSize: "12px",
                  }}
                />
                <Bar
                  dataKey="count"
                  name="Violations"
                  fill="#17191A"
                  radius={[0, 8, 8, 0]}
                  maxBarSize={20}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Agent Compliance Summary */}
        <div className="vox-card p-6">
          <div className="flex items-center gap-2 mb-4">
            <ShieldCheck className="w-4 h-4 text-[#17191A]" />
            <h2 className="text-base font-semibold text-[#17191A]">
              Agent Compliance Breakdown
            </h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-[#777D79] border-b border-[#E7EAE6]">
                <tr>
                  <th className="py-2.5 px-2 font-medium">Agent ID</th>
                  <th className="py-2.5 px-2 font-medium">Calls</th>
                  <th className="py-2.5 px-2 font-medium">Violations</th>
                  <th className="py-2.5 px-2 font-medium">Avg Risk</th>
                  <th className="py-2.5 px-2 font-medium">Clean Rate</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E7EAE6]">
                {agentStats.map((ag) => (
                  <tr key={ag.agent_id}>
                    <td className="py-3 px-2 font-mono font-medium text-[#17191A]">
                      {ag.agent_id}
                    </td>
                    <td className="py-3 px-2 font-mono text-[#777D79]">{ag.calls}</td>
                    <td className="py-3 px-2 font-mono text-[#17191A]">{ag.violations}</td>
                    <td className="py-3 px-2 font-mono text-[#777D79]">{ag.avgRisk}</td>
                    <td className="py-3 px-2">
                      <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-[#DFFF65] text-[#17191A]">
                        {ag.compliancePct}%
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Highest Risk Calls */}
      <div className="vox-card p-6">
        <h2 className="text-base font-semibold text-[#17191A] mb-4">
          Highest-Risk Audited Calls
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-[#777D79] border-b border-[#E7EAE6]">
              <tr>
                <th className="py-2.5 px-3 font-medium">Call ID</th>
                <th className="py-2.5 px-3 font-medium">Agent</th>
                <th className="py-2.5 px-3 font-medium">Risk Score</th>
                <th className="py-2.5 px-3 font-medium">Severity</th>
                <th className="py-2.5 px-3 font-medium">Violations</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E7EAE6]">
              {[...audits]
                .sort((a, b) => b.risk_score - a.risk_score)
                .slice(0, 8)
                .map((a) => (
                  <tr
                    key={a.audit_id}
                    onClick={() => onOpenCall(a.call_id)}
                    className="hover:bg-[#F3F5F2]/80 cursor-pointer"
                  >
                    <td className="py-3 px-3 font-mono font-medium text-[#17191A]">
                      {a.call_id}
                    </td>
                    <td className="py-3 px-3 font-mono text-[#777D79]">{a.agent_id}</td>
                    <td className="py-3 px-3 font-mono text-[#17191A]">
                      {a.risk_score.toFixed(1)}
                    </td>
                    <td className="py-3 px-3">
                      <SeverityBadge level={a.overall_risk_level} />
                    </td>
                    <td className="py-3 px-3 font-mono text-[#777D79]">
                      {a.violation_count}
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
