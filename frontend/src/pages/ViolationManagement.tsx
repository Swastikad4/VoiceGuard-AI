import { useEffect, useState } from "react";
import { CheckCircle, Eye, Shield, XCircle } from "lucide-react";
import { api } from "../api/client";
import { ReviewBadge, SeverityBadge } from "../components/Badges";
import type { AuthUser, ReviewStatus, ViolationItem } from "../types";

interface ViolationManagementProps {
  user: AuthUser | null;
  onRequireLogin: () => void;
  onOpenCall: (callId: string) => void;
}

export function ViolationManagement({
  user,
  onRequireLogin,
  onOpenCall,
}: ViolationManagementProps) {
  const [items, setItems] = useState<ViolationItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [severityFilter, setSeverityFilter] = useState("");
  const [reviewFilter, setReviewFilter] = useState("");

  const [selected, setSelected] = useState<ViolationItem | null>(null);
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const res = await api.listViolations({
        severity: severityFilter,
        review_status: reviewFilter,
        limit: "100",
      });
      setItems(res.items);
      setTotal(res.total);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [severityFilter, reviewFilter]);

  const handleReview = async (status: ReviewStatus) => {
    if (!selected) return;
    if (!user) {
      onRequireLogin();
      return;
    }
    setSubmitting(true);
    setFeedback(null);
    try {
      await api.reviewViolation(selected.violation_id, status, notes, user.token);
      setFeedback(`Updated ${selected.violation_id} to ${status}. Machine evidence preserved.`);
      setSelected(null);
      setNotes("");
      await load();
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Failed to update review");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-[#17191A] tracking-tight">
            Violations
          </h1>
          <p className="text-sm text-[#777D79] mt-0.5">
            Compliance triage queue ({total} findings). Human dismissal never erases original audit evidence.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value)}
            className="px-4 py-2 rounded-full bg-white border border-[#E7EAE6] text-xs font-medium text-[#17191A]"
          >
            <option value="">All Severities</option>
            <option value="CRITICAL">CRITICAL</option>
            <option value="HIGH">HIGH</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="LOW">LOW</option>
          </select>
          <select
            value={reviewFilter}
            onChange={(e) => setReviewFilter(e.target.value)}
            className="px-4 py-2 rounded-full bg-white border border-[#E7EAE6] text-xs font-medium text-[#17191A]"
          >
            <option value="">All Review States</option>
            <option value="OPEN">OPEN</option>
            <option value="CONFIRMED">CONFIRMED</option>
            <option value="DISMISSED">DISMISSED</option>
          </select>
        </div>
      </div>

      {feedback && (
        <div className="p-3.5 rounded-2xl bg-[#DFFF65] border border-[#cde856] text-xs font-medium text-[#17191A]">
          {feedback}
        </div>
      )}

      <div className="vox-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F3F5F2]/70 text-[#777D79] border-b border-[#E7EAE6]">
              <tr>
                <th className="py-3.5 px-4 font-medium">Violation ID</th>
                <th className="py-3.5 px-4 font-medium">Call ID</th>
                <th className="py-3.5 px-4 font-medium">Severity</th>
                <th className="py-3.5 px-4 font-medium">Category</th>
                <th className="py-3.5 px-4 font-medium">Evidence</th>
                <th className="py-3.5 px-4 font-medium">Review</th>
                <th className="py-3.5 px-4 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E7EAE6]">
              {loading ? (
                <tr>
                  <td colSpan={7} className="py-10 text-center text-[#777D79]">
                    Loading violations...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-10 text-center text-[#777D79]">
                    No violations match the selected filters.
                  </td>
                </tr>
              ) : (
                items.map((v) => (
                  <tr key={v.violation_id} className="hover:bg-[#F3F5F2]/60">
                    <td className="py-3.5 px-4 font-mono text-[#777D79]">
                      {v.violation_id}
                    </td>
                    <td className="py-3.5 px-4">
                      <button
                        onClick={() => onOpenCall(v.call_id)}
                        className="font-mono font-medium text-[#17191A] hover:underline"
                      >
                        {v.call_id}
                      </button>
                    </td>
                    <td className="py-3.5 px-4">
                      <SeverityBadge level={v.severity} />
                    </td>
                    <td className="py-3.5 px-4 text-[#17191A] capitalize">
                      {v.category.replace(/_/g, " ")}
                    </td>
                    <td className="py-3.5 px-4 max-w-md">
                      <div className="text-[#17191A] truncate">"{v.offending_statement}"</div>
                      <div className="text-[11px] text-[#777D79] truncate">{v.evidence}</div>
                    </td>
                    <td className="py-3.5 px-4">
                      <ReviewBadge status={v.review_status} />
                      {v.reviewed_by && (
                        <div className="text-[10px] text-[#777D79] mt-1">
                          by {v.reviewed_by}
                        </div>
                      )}
                    </td>
                    <td className="py-3.5 px-4">
                      <div className="flex items-center gap-2">
                        <button
                          onClick={() => {
                            setSelected(v);
                            setNotes(v.review_notes || "");
                          }}
                          className="px-3 py-1.5 rounded-full bg-[#17191A] hover:bg-[#2a2d2f] text-white font-medium"
                        >
                          Review
                        </button>
                        <button
                          onClick={() => onOpenCall(v.call_id)}
                          className="p-1.5 rounded-full bg-[#F3F5F2] text-[#17191A] hover:bg-[#DFFF65]"
                          title="View Call"
                        >
                          <Eye className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Review Modal */}
      {selected && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#17191A]/40 backdrop-blur-sm p-4">
          <div className="vox-card w-full max-w-lg p-6 space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <div className="w-9 h-9 rounded-xl bg-[#ECEFE9] flex items-center justify-center">
                  <Shield className="w-4 h-4 text-[#17191A]" />
                </div>
                <h2 className="text-base font-semibold text-[#17191A]">
                  Review {selected.violation_id}
                </h2>
              </div>
              <SeverityBadge level={selected.severity} />
            </div>

            <div className="p-3.5 rounded-2xl bg-[#F3F5F2] border border-[#E7EAE6] text-xs space-y-1.5">
              <div className="text-[#777D79]">
                Immutable Machine Evidence ({selected.policy_id} · {selected.policy_version})
              </div>
              <div className="text-[#17191A] font-medium">
                "{selected.offending_statement}"
              </div>
              <div className="text-[#777D79]">{selected.evidence}</div>
            </div>

            <div>
              <label className="block text-xs font-medium text-[#17191A] mb-1.5">
                Reviewer Notes
              </label>
              <textarea
                rows={3}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Enter compliance notes or dismissal justification..."
                className="w-full px-3.5 py-2.5 rounded-2xl bg-[#F3F5F2] border border-[#E7EAE6] text-xs text-[#17191A] focus:outline-none focus:border-[#17191A]"
              />
            </div>

            {!user && (
              <div className="p-3 rounded-2xl bg-amber-50 border border-amber-200 text-xs text-amber-800">
                Sign in as reviewer or admin to submit a decision.
              </div>
            )}

            <div className="flex flex-wrap items-center justify-end gap-2 pt-2">
              <button
                onClick={() => setSelected(null)}
                className="px-4 py-2 rounded-full bg-[#ECEFE9] text-xs font-medium text-[#17191A]"
              >
                Cancel
              </button>
              <button
                disabled={submitting}
                onClick={() => handleReview("DISMISSED")}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-white border border-[#E7EAE6] hover:bg-[#F3F5F2] text-xs font-medium text-[#17191A]"
              >
                <XCircle className="w-3.5 h-3.5" />
                Dismiss
              </button>
              <button
                disabled={submitting}
                onClick={() => handleReview("CONFIRMED")}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-[#17191A] hover:bg-[#2a2d2f] text-xs font-semibold text-[#DFFF65]"
              >
                <CheckCircle className="w-3.5 h-3.5" />
                Confirm Violation
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
