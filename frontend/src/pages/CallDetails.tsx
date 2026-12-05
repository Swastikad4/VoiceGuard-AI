import { useEffect, useState } from "react";
import { AlertTriangle, ArrowLeft, Bot, CheckCircle2, User } from "lucide-react";
import { api } from "../api/client";
import { ReviewBadge, SeverityBadge, StatusBadge } from "../components/Badges";
import type { CallDetail, ViolationItem } from "../types";

interface CallDetailsProps {
  callId: string;
  onBack: () => void;
}

export function CallDetails({ callId, onBack }: CallDetailsProps) {
  const [detail, setDetail] = useState<CallDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    api
      .getCallDetail(callId)
      .then(setDetail)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load call"))
      .finally(() => setLoading(false));
  }, [callId]);

  if (loading) {
    return <div className="p-8 text-sm text-[#777D79]">Loading call audit report...</div>;
  }

  if (error || !detail) {
    return (
      <div className="space-y-4">
        <button
          onClick={onBack}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[#17191A] hover:underline"
        >
          <ArrowLeft className="w-4 h-4" />
          Back to Call Audits
        </button>
        <div className="vox-card p-6 text-rose-700 text-sm">
          {error || "Call not found"}
        </div>
      </div>
    );
  }

  const violationsByTurn = new Map<number, ViolationItem[]>();
  for (const v of detail.audit?.violations || []) {
    if (v.utterance_index !== null && v.utterance_index !== undefined) {
      const existing = violationsByTurn.get(v.utterance_index) || [];
      existing.push(v);
      violationsByTurn.set(v.utterance_index, existing);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1.5">
          <button
            onClick={onBack}
            className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-white border border-[#E7EAE6] text-xs font-medium text-[#17191A] hover:bg-[#ECEFE9]"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            Back to Call Audits
          </button>
          <h1 className="text-2xl font-semibold text-[#17191A] font-mono">
            {detail.call_id}
          </h1>
          <p className="text-xs text-[#777D79]">
            Audit <span className="font-mono text-[#17191A]">{detail.audit_id}</span> · Agent{" "}
            <span className="font-mono text-[#17191A]">{detail.agent_id}</span> · Customer{" "}
            <span className="font-mono text-[#17191A]">{detail.customer_id}</span>
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <StatusBadge status={detail.status} />
          {detail.audit && <SeverityBadge level={detail.audit.overall_risk_level} />}
        </div>
      </div>

      {/* Audit Metadata Card */}
      {detail.audit && (
        <div className="vox-card p-5 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4 text-xs">
          <div>
            <div className="text-[#777D79]">Risk Score</div>
            <div className="font-mono text-lg font-semibold text-[#17191A] mt-0.5">
              {detail.audit.risk_score.toFixed(1)} / 100
            </div>
          </div>
          <div>
            <div className="text-[#777D79]">Policy Version</div>
            <div className="font-mono text-sm font-semibold text-[#17191A] mt-1">
              {detail.audit.policy_version}
            </div>
          </div>
          <div>
            <div className="text-[#777D79]">Eval Method</div>
            <div className="font-mono text-sm text-[#17191A] mt-1">
              {detail.audit.evaluation_method}
            </div>
          </div>
          <div>
            <div className="text-[#777D79]">LLM Provider</div>
            <div className="font-mono text-sm text-[#17191A] mt-1">
              {detail.audit.llm_provider}
            </div>
          </div>
          <div>
            <div className="text-[#777D79]">Duration</div>
            <div className="font-mono text-sm text-[#17191A] mt-1">
              {detail.audit.processing_duration_ms.toFixed(2)} ms
            </div>
          </div>
          <div>
            <div className="text-[#777D79]">Audit Lock</div>
            <div className="mt-1">
              <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-[#DFFF65] text-[#17191A]">
                {detail.audit.is_locked ? "LOCKED" : "UNLOCKED"}
              </span>
            </div>
          </div>
          <div className="col-span-2 sm:col-span-3 lg:col-span-6 pt-3 border-t border-[#E7EAE6] text-[#17191A]">
            <span className="text-[#777D79] font-medium">Summary: </span>
            {detail.audit.summary}
          </div>
        </div>
      )}

      {detail.last_error && (
        <div className="p-4 rounded-2xl bg-rose-50 border border-rose-200 text-xs text-rose-700">
          <strong>Failure Reason:</strong> {detail.last_error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Transcript */}
        <div className="vox-card p-6 lg:col-span-2 space-y-4">
          <h2 className="text-base font-semibold text-[#17191A]">
            Conversation Transcript ({detail.utterances.length} turns)
          </h2>
          <div className="space-y-3">
            {detail.utterances.map((u) => {
              const turnViolations = violationsByTurn.get(u.sequence_index) || [];
              const isOffending = turnViolations.length > 0;
              const isAgent = u.speaker === "agent";

              return (
                <div
                  key={u.sequence_index}
                  className={`p-4 rounded-2xl border transition-colors ${
                    isOffending
                      ? "bg-[#F2FBC8]/70 border-[#17191A]"
                      : isAgent
                      ? "bg-[#F3F5F2] border-[#E7EAE6]"
                      : "bg-white border-[#E7EAE6]"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                    <div className="flex items-center gap-2">
                      <div className="w-6 h-6 rounded-full bg-white border border-[#E7EAE6] flex items-center justify-center">
                        {isAgent ? (
                          <Bot className="w-3.5 h-3.5 text-[#17191A]" />
                        ) : (
                          <User className="w-3.5 h-3.5 text-[#777D79]" />
                        )}
                      </div>
                      <span className="text-xs font-semibold uppercase tracking-wide text-[#17191A]">
                        {u.speaker}
                      </span>
                      <span className="text-[11px] font-mono text-[#777D79]">
                        #{u.sequence_index}
                      </span>
                      {u.contains_sensitive_info && (
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200">
                          Sensitive: {u.sensitive_tags.join(", ")}
                        </span>
                      )}
                    </div>
                    <span className="text-[11px] font-mono text-[#777D79]">
                      {u.timestamp || "No timestamp"}
                    </span>
                  </div>
                  <p className="text-sm text-[#17191A] leading-relaxed">{u.text}</p>
                  {isOffending && (
                    <div className="mt-2.5 flex flex-wrap gap-2">
                      {turnViolations.map((tv) => (
                        <span
                          key={tv.violation_id}
                          className="inline-flex items-center gap-1.5 text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-[#17191A] text-[#DFFF65]"
                        >
                          <AlertTriangle className="w-3 h-3" />
                          {tv.policy_id} ({tv.severity})
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* Violations Panel */}
        <div className="vox-card p-6 space-y-4">
          <h2 className="text-base font-semibold text-[#17191A]">
            Detected Violations ({detail.audit?.violations.length || 0})
          </h2>
          {!detail.audit || detail.audit.violations.length === 0 ? (
            <div className="p-6 rounded-2xl bg-[#F2FBC8]/70 border border-[#D9EF7D] text-center space-y-2">
              <CheckCircle2 className="w-6 h-6 text-[#17191A] mx-auto" />
              <div className="text-sm font-semibold text-[#17191A]">
                All Clear — Compliant Call
              </div>
              <p className="text-xs text-[#777D79]">
                No policy or safety breaches detected.
              </p>
            </div>
          ) : (
            <div className="space-y-4">
              {detail.audit.violations.map((v) => (
                <div
                  key={v.violation_id}
                  className="p-4 rounded-2xl bg-[#F3F5F2] border border-[#E7EAE6] space-y-2.5 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-[#17191A]">
                      {v.policy_id}
                    </span>
                    <SeverityBadge level={v.severity} />
                  </div>
                  <div className="text-[#17191A] font-medium capitalize">
                    {v.category.replace(/_/g, " ")}
                  </div>
                  <div className="p-2.5 rounded-xl bg-white border border-[#E7EAE6] text-[#17191A]">
                    "{v.offending_statement}"
                  </div>
                  <div className="text-[#777D79] leading-relaxed">
                    <strong className="text-[#17191A]">Evidence:</strong> {v.evidence}
                  </div>
                  <div className="text-[#777D79] leading-relaxed">
                    <strong className="text-[#17191A]">Action:</strong>{" "}
                    {v.recommended_action}
                  </div>
                  <div className="pt-2 border-t border-[#E7EAE6] flex items-center justify-between text-[11px] text-[#777D79]">
                    <span>Signal: {v.confidence_score.toFixed(2)}</span>
                    <ReviewBadge status={v.review_status} />
                  </div>
                  {v.reviewed_by && (
                    <div className="text-[11px] text-[#777D79]">
                      Reviewed by <strong className="text-[#17191A]">{v.reviewed_by}</strong>:{" "}
                      {v.review_notes || "No notes"}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
