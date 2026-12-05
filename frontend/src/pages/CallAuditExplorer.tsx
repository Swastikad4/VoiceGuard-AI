import { useEffect, useState } from "react";
import { Download, Search } from "lucide-react";
import { api } from "../api/client";
import { SeverityBadge, StatusBadge } from "../components/Badges";
import type { AuditListItem } from "../types";

interface CallAuditExplorerProps {
  onOpenCall: (callId: string) => void;
}

export function CallAuditExplorer({ onOpenCall }: CallAuditExplorerProps) {
  const [items, setItems] = useState<AuditListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);

  const [search, setSearch] = useState("");
  const [agentId, setAgentId] = useState("");
  const [riskLevel, setRiskLevel] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [category, setCategory] = useState("");
  const [dateFrom, setDateFrom] = useState("");

  const filterParams: Record<string, string> = {
    search,
    agent_id: agentId,
    risk_level: riskLevel,
    status: statusFilter,
    category,
    date_from: dateFrom ? new Date(dateFrom).toISOString() : "",
  };

  const loadAudits = async () => {
    setLoading(true);
    try {
      const res = await api.listAudits({ ...filterParams, limit: "100" });
      setItems(res.items);
      setTotal(res.total);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAudits();
  }, [riskLevel, statusFilter, category, dateFrom]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-[#17191A] tracking-tight">
            Call Audits
          </h1>
          <p className="text-sm text-[#777D79] mt-0.5">
            Search, filter, and export immutable audit records ({total} total)
          </p>
        </div>
        <div className="flex items-center gap-2">
          <a
            href={api.getExportUrl("csv", filterParams)}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-white hover:bg-[#ECEFE9] border border-[#E7EAE6] text-xs font-medium text-[#17191A]"
          >
            <Download className="w-3.5 h-3.5" />
            Export CSV
          </a>
          <a
            href={api.getExportUrl("json", filterParams)}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-[#17191A] hover:bg-[#2a2d2f] text-xs font-medium text-white"
          >
            <Download className="w-3.5 h-3.5 text-[#DFFF65]" />
            Export JSON
          </a>
        </div>
      </div>

      {/* Filters */}
      <div className="vox-card p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
        <div className="lg:col-span-2 relative">
          <Search className="w-4 h-4 text-[#777D79] absolute left-3.5 top-2.5" />
          <input
            type="text"
            placeholder="Search Call ID, Audit ID, Agent..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && loadAudits()}
            className="w-full pl-9 pr-3.5 py-2 rounded-full bg-[#F3F5F2] border border-[#E7EAE6] text-xs text-[#17191A] focus:outline-none focus:border-[#17191A]"
          />
        </div>
        <input
          type="text"
          placeholder="Filter Agent ID..."
          value={agentId}
          onChange={(e) => setAgentId(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && loadAudits()}
          className="px-3.5 py-2 rounded-full bg-[#F3F5F2] border border-[#E7EAE6] text-xs text-[#17191A] focus:outline-none focus:border-[#17191A]"
        />
        <select
          value={riskLevel}
          onChange={(e) => setRiskLevel(e.target.value)}
          className="px-3.5 py-2 rounded-full bg-[#F3F5F2] border border-[#E7EAE6] text-xs text-[#17191A] focus:outline-none focus:border-[#17191A]"
        >
          <option value="">All Risk Levels</option>
          <option value="CRITICAL">CRITICAL</option>
          <option value="HIGH">HIGH</option>
          <option value="MEDIUM">MEDIUM</option>
          <option value="LOW">LOW</option>
          <option value="SAFE">SAFE</option>
        </select>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="px-3.5 py-2 rounded-full bg-[#F3F5F2] border border-[#E7EAE6] text-xs text-[#17191A] focus:outline-none focus:border-[#17191A]"
        >
          <option value="">All Audit Statuses</option>
          <option value="COMPLETED">COMPLETED</option>
          <option value="FAILED">FAILED</option>
          <option value="QUARANTINED">QUARANTINED</option>
        </select>
        <div className="flex gap-2">
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="w-full px-3 py-2 rounded-full bg-[#F3F5F2] border border-[#E7EAE6] text-xs text-[#17191A] focus:outline-none focus:border-[#17191A]"
          />
          <button
            onClick={loadAudits}
            className="px-4 py-2 rounded-full bg-[#DFFF65] hover:bg-[#D3F849] text-[#17191A] font-semibold text-xs shrink-0"
          >
            Apply
          </button>
        </div>
      </div>

      {/* Category Pills (matches reference pill tabs) */}
      <div className="flex flex-wrap gap-2 text-xs">
        {[
          "",
          "unauthorised_financial_commitment",
          "confidential_disclosure",
          "authentication_secret_request",
          "misleading_claims",
          "harmful_instructions",
          "inappropriate_communication",
          "missing_required_disclosure",
        ].map((cat) => (
          <button
            key={cat || "all"}
            onClick={() => setCategory(cat)}
            className={`px-3.5 py-1.5 rounded-full border transition-colors font-medium capitalize ${
              category === cat
                ? "bg-[#17191A] border-[#17191A] text-white"
                : "bg-white border-[#E7EAE6] text-[#777D79] hover:text-[#17191A]"
            }`}
          >
            {cat ? cat.replace(/_/g, " ") : "All Categories"}
          </button>
        ))}
      </div>

      {/* Table */}
      <div className="vox-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F3F5F2]/70 text-[#777D79] border-b border-[#E7EAE6]">
              <tr>
                <th className="py-3.5 px-4 font-medium">Call ID</th>
                <th className="py-3.5 px-4 font-medium">Agent</th>
                <th className="py-3.5 px-4 font-medium">Evaluated At</th>
                <th className="py-3.5 px-4 font-medium">Status</th>
                <th className="py-3.5 px-4 font-medium">Risk Level</th>
                <th className="py-3.5 px-4 font-medium">Risk Score</th>
                <th className="py-3.5 px-4 font-medium">Violations</th>
                <th className="py-3.5 px-4 font-medium">Duration</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E7EAE6]">
              {loading ? (
                <tr>
                  <td colSpan={8} className="py-10 text-center text-[#777D79]">
                    Loading audit records...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-10 text-center text-[#777D79]">
                    No matching call audits found.
                  </td>
                </tr>
              ) : (
                items.map((item) => (
                  <tr
                    key={item.audit_id}
                    onClick={() => onOpenCall(item.call_id)}
                    className="hover:bg-[#F3F5F2]/70 cursor-pointer transition-colors"
                  >
                    <td className="py-3.5 px-4 font-mono font-medium text-[#17191A]">
                      {item.call_id}
                    </td>
                    <td className="py-3.5 px-4 font-mono text-[#777D79]">
                      {item.agent_id}
                    </td>
                    <td className="py-3.5 px-4 text-[#777D79]">
                      {item.evaluated_at
                        ? new Date(item.evaluated_at).toLocaleString()
                        : "—"}
                    </td>
                    <td className="py-3.5 px-4">
                      <StatusBadge status={item.evaluation_status} />
                    </td>
                    <td className="py-3.5 px-4">
                      <SeverityBadge level={item.overall_risk_level} />
                    </td>
                    <td className="py-3.5 px-4 font-mono text-[#17191A]">
                      {item.risk_score.toFixed(1)}
                    </td>
                    <td className="py-3.5 px-4 font-mono text-[#17191A]">
                      {item.violation_count}
                    </td>
                    <td className="py-3.5 px-4 font-mono text-[#777D79]">
                      {item.processing_duration_ms.toFixed(2)} ms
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
