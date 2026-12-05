import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Clock,
  PhoneCall,
  RefreshCw,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api/client";
import { SeverityBadge } from "../components/Badges";
import type { AuditListItem, OverviewMetrics, ViolationItem } from "../types";

interface ExecutiveDashboardProps {
  onOpenCall: (callId: string) => void;
  onNavigate?: (page: "explorer" | "violations" | "analytics") => void;
}

type DateRangeKey = "all" | "today" | "7d" | "30d";

const SEVERITY_FILLS: Record<string, string> = {
  CRITICAL: "#17191A",
  HIGH: "#E11D48",
  MEDIUM: "#D97706",
  LOW: "#9CA3AF",
};

export function ExecutiveDashboard({
  onOpenCall,
  onNavigate,
}: ExecutiveDashboardProps) {
  const [overview, setOverview] = useState<OverviewMetrics | null>(null);
  const [recentAudits, setRecentAudits] = useState<AuditListItem[]>([]);
  const [recentViolations, setRecentViolations] = useState<ViolationItem[]>([]);
  const [dateRange, setDateRange] = useState<DateRangeKey>("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const dateFromIso = useMemo(() => {
    const now = new Date();
    if (dateRange === "today") {
      return new Date(now.getFullYear(), now.getMonth(), now.getDate()).toISOString();
    }
    if (dateRange === "7d") {
      return new Date(now.getTime() - 7 * 86400_000).toISOString();
    }
    if (dateRange === "30d") {
      return new Date(now.getTime() - 30 * 86400_000).toISOString();
    }
    return "";
  }, [dateRange]);

  const load = async () => {
    try {
      setError(null);
      const [ovRes, violRes, auditRes] = await Promise.all([
        api.getOverview(),
        api.listViolations({ limit: "6" }),
        dateFromIso
          ? api.listAudits({ limit: "200", date_from: dateFromIso })
          : Promise.resolve(null),
      ]);
      setOverview(ovRes);
      setRecentViolations(violRes.items);
      if (auditRes) {
        setRecentAudits(auditRes.items);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    const timer = setInterval(load, 15000);
    return () => clearInterval(timer);
  }, [dateFromIso]);

  const kpis = useMemo(() => {
    if (!overview) return null;
    if (dateRange === "all") {
      return {
        totalCalls: overview.kpis.total_calls,
        callsAudited: overview.kpis.calls_audited,
        pendingAudits: overview.kpis.calls_pending,
        violations: overview.kpis.total_violations,
      };
    }
    const auditedCount = recentAudits.filter(
      (a) => a.evaluation_status === "COMPLETED" || a.evaluation_status === "QUARANTINED"
    ).length;
    const violationSum = recentAudits.reduce((sum, a) => sum + a.violation_count, 0);
    return {
      totalCalls: recentAudits.length,
      callsAudited: auditedCount,
      pendingAudits: overview.kpis.calls_pending,
      violations: violationSum,
    };
  }, [overview, recentAudits, dateRange]);

  if (loading && !overview) {
    return (
      <div className="p-10 text-sm text-[#777D79]">
        Loading VoiceGuard AI overview...
      </div>
    );
  }

  if (error && !overview) {
    return (
      <div className="vox-card p-8 text-sm text-rose-700">
        Unable to connect to VoiceGuard AI API: {error}
      </div>
    );
  }

  if (!overview || !kpis) return null;

  const cards = [
    {
      label: "Total Calls",
      value: kpis.totalCalls,
      icon: PhoneCall,
      accent: false,
    },
    {
      label: "Calls Audited",
      value: kpis.callsAudited,
      icon: CheckCircle2,
      accent: false,
    },
    {
      label: "Pending Audits",
      value: kpis.pendingAudits,
      icon: Clock,
      accent: false,
    },
    {
      label: "Violations",
      value: kpis.violations,
      icon: AlertTriangle,
      accent: true,
    },
  ];

  return (
    <div className="space-y-6">
      {/* Simple Header + Subtle Date Filter & Refresh */}
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-[#17191A] tracking-tight">
            Good evening, Admin
          </h1>
          <p className="text-sm text-[#777D79] mt-1">
            Monitor your AI voice agents and ensure every conversation stays compliant.
          </p>
        </div>

        <div className="flex items-center gap-2 self-start sm:self-auto">
          <div className="inline-flex items-center bg-white/80 border border-[#E7EAE6] rounded-full p-0.5 text-xs">
            {(
              [
                { id: "all", label: "All" },
                { id: "today", label: "Today" },
                { id: "7d", label: "7D" },
                { id: "30d", label: "30D" },
              ] as { id: DateRangeKey; label: string }[]
            ).map((opt) => (
              <button
                key={opt.id}
                onClick={() => setDateRange(opt.id)}
                className={`px-3 py-1.5 rounded-full font-medium transition-colors ${
                  dateRange === opt.id
                    ? "bg-[#17191A] text-white"
                    : "text-[#777D79] hover:text-[#17191A]"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <button
            onClick={load}
            title="Refresh metrics"
            aria-label="Refresh metrics"
            className="p-2 rounded-full bg-white/80 hover:bg-white border border-[#E7EAE6] text-[#777D79] hover:text-[#17191A] transition-colors"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* 4 Clean KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {cards.map((card) => {
          const Icon = card.icon;
          return (
            <div
              key={card.label}
              className={`${card.accent ? "vox-card-lime" : "vox-card"} p-5`}
            >
              <div className="flex items-center justify-between">
                <span className="text-sm font-medium text-[#777D79] data-[accent=true]:text-[#17191A]" data-accent={card.accent}>
                  {card.label}
                </span>
                <div
                  className={`w-8 h-8 rounded-xl flex items-center justify-center ${
                    card.accent ? "bg-white" : "bg-[#F3F5F2]"
                  }`}
                >
                  <Icon className="w-4 h-4 text-[#17191A]" />
                </div>
              </div>
              <div className="mt-4 text-3xl font-semibold tracking-tight text-[#17191A]">
                {card.value.toLocaleString()}
              </div>
            </div>
          );
        })}
      </div>

      {/* 2 Clean Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Calls Over Time */}
        <div className="vox-card p-6 lg:col-span-8">
          <div className="flex items-center justify-between mb-5">
            <h2 className="text-base font-semibold text-[#17191A]">
              Calls Over Time
            </h2>
            <div className="flex items-center gap-4 text-xs text-[#777D79]">
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full bg-[#17191A]" />
                Safe
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full bg-[#DFFF65] border border-[#b8d83d]" />
                Violations
              </span>
            </div>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={overview.calls_over_time} barGap={4}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E7EAE6" vertical={false} />
                <XAxis
                  dataKey="time"
                  stroke="#777D79"
                  fontSize={11}
                  tickLine={false}
                  axisLine={false}
                />
                <YAxis
                  stroke="#777D79"
                  fontSize={11}
                  tickLine={false}
                  axisLine={false}
                />
                <Tooltip
                  cursor={{ fill: "#F3F5F2" }}
                  contentStyle={{
                    backgroundColor: "#FFFFFF",
                    borderColor: "#E7EAE6",
                    borderRadius: "14px",
                    fontSize: "12px",
                    color: "#17191A",
                  }}
                />
                <Bar
                  dataKey="safe"
                  name="Safe"
                  fill="#17191A"
                  radius={[8, 8, 8, 8]}
                  maxBarSize={24}
                />
                <Bar
                  dataKey="violations"
                  name="Violations"
                  fill="#DFFF65"
                  stroke="#BFD94E"
                  radius={[8, 8, 8, 8]}
                  maxBarSize={24}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Violation Severity Distribution */}
        <div className="vox-card p-6 lg:col-span-4 flex flex-col justify-between">
          <h2 className="text-base font-semibold text-[#17191A]">
            Violation Severity Distribution
          </h2>
          <div className="h-48 my-2">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={overview.severity_distribution}
                  dataKey="count"
                  nameKey="severity"
                  cx="50%"
                  cy="50%"
                  innerRadius={48}
                  outerRadius={74}
                  paddingAngle={4}
                  stroke="none"
                >
                  {overview.severity_distribution.map((entry) => (
                    <Cell
                      key={entry.severity}
                      fill={SEVERITY_FILLS[entry.severity] || "#9CA3AF"}
                    />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#FFFFFF",
                    borderColor: "#E7EAE6",
                    borderRadius: "14px",
                    fontSize: "12px",
                  }}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="grid grid-cols-2 gap-2 text-xs">
            {overview.severity_distribution.map((item) => (
              <div
                key={item.severity}
                className="flex items-center justify-between px-3 py-1.5 rounded-xl bg-[#F3F5F2]"
              >
                <span className="flex items-center gap-1.5 text-[#17191A] font-medium">
                  <span
                    className="w-2 h-2 rounded-full"
                    style={{
                      backgroundColor: SEVERITY_FILLS[item.severity] || "#9CA3AF",
                    }}
                  />
                  {item.severity}
                </span>
                <span className="font-mono text-[#777D79]">{item.count}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Simple Recent Violations Table */}
      <div className="vox-card p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-base font-semibold text-[#17191A]">
            Recent Violations
          </h2>
          {onNavigate && (
            <button
              onClick={() => onNavigate("violations")}
              className="inline-flex items-center gap-1 text-xs font-medium text-[#777D79] hover:text-[#17191A] transition-colors"
            >
              View all
              <ArrowUpRight className="w-3.5 h-3.5" />
            </button>
          )}
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-[#777D79] border-b border-[#E7EAE6]">
              <tr>
                <th className="py-3 px-3 font-medium">Call ID</th>
                <th className="py-3 px-3 font-medium">Violation</th>
                <th className="py-3 px-3 font-medium">Severity</th>
                <th className="py-3 px-3 font-medium">Time</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E7EAE6]">
              {recentViolations.length === 0 ? (
                <tr>
                  <td colSpan={4} className="py-8 text-center text-[#777D79]">
                    No violations detected.
                  </td>
                </tr>
              ) : (
                recentViolations.map((v) => (
                  <tr
                    key={v.violation_id}
                    onClick={() => onOpenCall(v.call_id)}
                    className="hover:bg-[#F3F5F2]/80 cursor-pointer transition-colors"
                  >
                    <td className="py-3.5 px-3 font-mono font-medium text-[#17191A]">
                      {v.call_id}
                    </td>
                    <td className="py-3.5 px-3 text-[#17191A] capitalize">
                      {v.category.replace(/_/g, " ")}
                    </td>
                    <td className="py-3.5 px-3">
                      <SeverityBadge level={v.severity} />
                    </td>
                    <td className="py-3.5 px-3 text-[#777D79] whitespace-nowrap">
                      {v.created_at
                        ? new Date(v.created_at).toLocaleString()
                        : "—"}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
