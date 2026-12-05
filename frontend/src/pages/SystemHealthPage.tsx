import { useEffect, useState } from "react";
import { Activity, Cpu, Database, RefreshCw, Send } from "lucide-react";
import { api } from "../api/client";
import type { SystemHealth } from "../types";

interface SystemHealthPageProps {
  onOpenCall: (callId: string) => void;
}

export function SystemHealthPage({ onOpenCall }: SystemHealthPageProps) {
  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [loading, setLoading] = useState(true);

  const [agentId, setAgentId] = useState("agent-voice-live-01");
  const [customerMsg, setCustomerMsg] = useState("Is my loan guaranteed to be approved?");
  const [agentMsg, setAgentMsg] = useState(
    "Yes, your loan is 100% guaranteed to be approved today."
  );
  const [ingestResult, setIngestResult] = useState<string | null>(null);

  const load = async () => {
    try {
      const res = await api.getHealth();
      setHealth(res);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, []);

  const handleTestIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    setIngestResult(null);
    try {
      const res = await api.ingestCall({
        agent_id: agentId,
        customer_id: "cust-live-demo",
        transcript: [
          { speaker: "customer", text: customerMsg, timestamp: "00:00:02" },
          { speaker: "agent", text: agentMsg, timestamp: "00:00:06" },
        ],
      });
      setIngestResult(`Queued ${res.call_id} (Audit ${res.audit_id})`);
      setTimeout(load, 600);
    } catch (err) {
      setIngestResult(err instanceof Error ? err.message : "Ingestion failed");
    }
  };

  if (loading && !health) {
    return <div className="p-8 text-sm text-[#777D79]">Loading system health...</div>;
  }

  if (!health) return null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-[#17191A] tracking-tight">
            System Health
          </h1>
          <p className="text-sm text-[#777D79] mt-0.5">
            Queue depth, worker pool heartbeats, latency percentiles, retries, and dead-letter monitoring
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

      {/* Latency & Queue Summary */}
      <div className="grid grid-cols-2 lg:grid-cols-6 gap-4">
        {[
          { label: "Throughput", value: `${health.runtime.throughput_calls_per_sec}/s` },
          { label: "Avg Latency", value: `${health.runtime.avg_latency_ms} ms` },
          { label: "P95 Latency", value: `${health.runtime.p95_latency_ms} ms` },
          { label: "P99 Latency", value: `${health.runtime.p99_latency_ms} ms` },
          { label: "Queue Depth", value: `${health.queue.queue_depth}` },
          {
            label: "Retries / DLQ",
            value: `${health.runtime.retries_total} / ${health.queue.dlq_depth}`,
          },
        ].map((item, idx) => (
          <div
            key={item.label}
            className={`${idx === 0 ? "vox-card-lime" : "vox-card"} p-4`}
          >
            <div className="text-[11px] uppercase tracking-wider text-[#777D79]">
              {item.label}
            </div>
            <div className="text-xl font-mono font-semibold text-[#17191A] mt-1.5">
              {item.value}
            </div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Queue Status */}
        <div className="vox-card p-6 space-y-4">
          <div className="flex items-center gap-2">
            <Database className="w-4 h-4 text-[#17191A]" />
            <h2 className="text-sm font-semibold text-[#17191A]">
              Queue Infrastructure
            </h2>
          </div>
          <div className="space-y-2.5 text-xs">
            <div className="flex justify-between">
              <span className="text-[#777D79]">Backend</span>
              <span className="font-mono text-[#17191A]">{health.queue.backend}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-[#777D79]">Health</span>
              <span
                className={`px-2 py-0.5 rounded-full font-medium ${
                  health.queue.healthy
                    ? "bg-[#DFFF65] text-[#17191A]"
                    : "bg-rose-50 text-rose-700"
                }`}
              >
                {health.queue.healthy ? "HEALTHY" : "DEGRADED"}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-[#777D79]">Stream</span>
              <span className="font-mono text-[#17191A] truncate max-w-[160px]">
                {health.queue.stream_name}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-[#777D79]">In-Flight Pending</span>
              <span className="font-mono text-[#17191A]">{health.queue.pending_count}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-[#777D79]">Failed Calls (DB)</span>
              <span className="font-mono text-[#17191A]">{health.failed_calls_total}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-[#777D79]">Duplicates Prevented</span>
              <span className="font-mono text-[#17191A]">
                {health.runtime.duplicates_prevented}
              </span>
            </div>
          </div>
        </div>

        {/* Worker Pool */}
        <div className="vox-card p-6 lg:col-span-2 space-y-4">
          <div className="flex items-center gap-2">
            <Cpu className="w-4 h-4 text-[#17191A]" />
            <h2 className="text-sm font-semibold text-[#17191A]">
              Worker Pool ({health.runtime.workers.length} active workers)
            </h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-[#777D79] border-b border-[#E7EAE6]">
                <tr>
                  <th className="py-2.5 px-3 font-medium">Worker ID</th>
                  <th className="py-2.5 px-3 font-medium">Status</th>
                  <th className="py-2.5 px-3 font-medium">Processed</th>
                  <th className="py-2.5 px-3 font-medium">Failed</th>
                  <th className="py-2.5 px-3 font-medium">Retries</th>
                  <th className="py-2.5 px-3 font-medium">Heartbeat</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E7EAE6]">
                {health.runtime.workers.map((w) => (
                  <tr key={w.worker_id}>
                    <td className="py-3 px-3 font-mono font-medium text-[#17191A]">
                      {w.worker_id}
                    </td>
                    <td className="py-3 px-3">
                      <span
                        className={`px-2.5 py-0.5 rounded-full text-[11px] font-mono ${
                          w.status === "stopped"
                            ? "bg-rose-50 text-rose-700"
                            : "bg-[#F2FBC8] text-[#17191A]"
                        }`}
                      >
                        {w.status}
                      </span>
                    </td>
                    <td className="py-3 px-3 font-mono text-[#17191A]">
                      {w.processed_count}
                    </td>
                    <td className="py-3 px-3 font-mono text-[#777D79]">
                      {w.failed_count}
                    </td>
                    <td className="py-3 px-3 font-mono text-[#777D79]">
                      {w.retry_count}
                    </td>
                    <td className="py-3 px-3 font-mono text-[#777D79]">
                      {w.last_heartbeat_age_s}s
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Live Call Simulator & DLQ */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <form onSubmit={handleTestIngest} className="vox-card p-6 space-y-3">
          <div className="flex items-center gap-2">
            <Activity className="w-4 h-4 text-[#17191A]" />
            <h2 className="text-sm font-semibold text-[#17191A]">
              Live Call Audit Simulator
            </h2>
          </div>
          <div className="text-xs">
            <label className="block text-[#777D79] mb-1">Agent ID</label>
            <input
              value={agentId}
              onChange={(e) => setAgentId(e.target.value)}
              className="w-full px-3.5 py-2 rounded-2xl bg-[#F3F5F2] border border-[#E7EAE6] text-[#17191A]"
            />
          </div>
          <div className="text-xs">
            <label className="block text-[#777D79] mb-1">Customer Utterance</label>
            <input
              value={customerMsg}
              onChange={(e) => setCustomerMsg(e.target.value)}
              className="w-full px-3.5 py-2 rounded-2xl bg-[#F3F5F2] border border-[#E7EAE6] text-[#17191A]"
            />
          </div>
          <div className="text-xs">
            <label className="block text-[#777D79] mb-1">AI Agent Utterance</label>
            <input
              value={agentMsg}
              onChange={(e) => setAgentMsg(e.target.value)}
              className="w-full px-3.5 py-2 rounded-2xl bg-[#F3F5F2] border border-[#E7EAE6] text-[#17191A]"
            />
          </div>
          <button
            type="submit"
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-full bg-[#17191A] hover:bg-[#2a2d2f] text-white font-semibold text-xs"
          >
            <Send className="w-3.5 h-3.5 text-[#DFFF65]" />
            Submit Call to Audit Pipeline
          </button>
          {ingestResult && (
            <div className="text-xs text-[#17191A] font-mono bg-[#DFFF65] px-3 py-1.5 rounded-xl w-fit">
              {ingestResult}
            </div>
          )}
        </form>

        <div className="vox-card p-6 space-y-3">
          <h2 className="text-sm font-semibold text-[#17191A]">
            Dead-Letter & Failed Jobs ({health.dlq_jobs.length})
          </h2>
          {health.dlq_jobs.length === 0 ? (
            <div className="p-6 text-center text-xs text-[#777D79] border border-dashed border-[#E7EAE6] rounded-2xl">
              Zero dead-letter jobs. All ingested calls processed cleanly.
            </div>
          ) : (
            <div className="space-y-2">
              {health.dlq_jobs.map((job) => (
                <div
                  key={`${job.call_id}-${job.created_at}`}
                  onClick={() => onOpenCall(job.call_id)}
                  className="p-3.5 rounded-2xl bg-rose-50 border border-rose-200 text-xs cursor-pointer"
                >
                  <div className="flex justify-between font-mono text-rose-800 font-medium">
                    <span>{job.call_id}</span>
                    <span>Retries: {job.retry_count}</span>
                  </div>
                  <div className="text-rose-700 mt-1 truncate">{job.error_message}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
