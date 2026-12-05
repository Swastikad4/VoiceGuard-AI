import { useEffect, useState } from "react";
import { Edit3, History, Plus, Power, Shield } from "lucide-react";
import { api } from "../api/client";
import { SeverityBadge } from "../components/Badges";
import type { AuthUser, PolicyItem, PolicyVersionItem } from "../types";

interface PolicyManagementProps {
  user: AuthUser | null;
  onRequireLogin: () => void;
}

export function PolicyManagement({ user, onRequireLogin }: PolicyManagementProps) {
  const [policies, setPolicies] = useState<PolicyItem[]>([]);
  const [versions, setVersions] = useState<PolicyVersionItem[]>([]);
  const [activeVersion, setActiveVersion] = useState("v1.0.0");
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [editing, setEditing] = useState<PolicyItem | null>(null);
  const [creating, setCreating] = useState(false);

  const [formPolicyId, setFormPolicyId] = useState("");
  const [formName, setFormName] = useState("");
  const [formCategory, setFormCategory] = useState("custom_policy");
  const [formSeverity, setFormSeverity] = useState<"CRITICAL" | "HIGH" | "MEDIUM" | "LOW">("HIGH");
  const [formDescription, setFormDescription] = useState("");
  const [formAction, setFormAction] = useState("");
  const [formPattern, setFormPattern] = useState("");
  const [formCritLock, setFormCritLock] = useState(false);

  const loadAll = async () => {
    setLoading(true);
    try {
      const [polRes, verRes] = await Promise.all([
        api.listPolicies(),
        api.listPolicyVersions(),
      ]);
      setPolicies(polRes.items);
      setActiveVersion(polRes.active_policy_version);
      setVersions(verRes.items);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const ensureAdmin = () => {
    if (!user || user.role !== "admin") {
      onRequireLogin();
      return false;
    }
    return true;
  };

  const toggleActive = async (pol: PolicyItem) => {
    if (!ensureAdmin() || !user) return;
    setError(null);
    try {
      const res = await api.updatePolicy(
        pol.policy_id,
        { is_active: !pol.is_active },
        user.token
      );
      setMessage(
        `Policy ${pol.policy_id} ${res.policy.is_active ? "activated" : "deactivated"} (Bundle ${res.new_policy_version})`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Policy update failed");
    }
  };

  const openEdit = (pol: PolicyItem) => {
    setCreating(false);
    setEditing(pol);
    setFormPolicyId(pol.policy_id);
    setFormName(pol.name);
    setFormCategory(pol.category);
    setFormSeverity(pol.severity);
    setFormDescription(pol.description);
    setFormAction(pol.recommended_action);
    setFormPattern(pol.patterns[0] || "");
    setFormCritLock(pol.is_deterministic_critical);
  };

  const openCreate = () => {
    setEditing(null);
    setCreating(true);
    setFormPolicyId("POL-CUS-001");
    setFormName("");
    setFormCategory("custom_policy");
    setFormSeverity("HIGH");
    setFormDescription("");
    setFormAction("Flag for immediate compliance review.");
    setFormPattern("");
    setFormCritLock(false);
  };

  const saveForm = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ensureAdmin() || !user) return;
    setError(null);
    try {
      if (creating) {
        const res = await api.createPolicy(
          {
            policy_id: formPolicyId,
            name: formName,
            category: formCategory,
            severity: formSeverity,
            is_active: true,
            is_deterministic_critical: formCritLock,
            speaker_target: "agent",
            description: formDescription,
            recommended_action: formAction,
            patterns: [formPattern],
            negation_guards: [],
            required_disclosure_patterns: [],
          },
          user.token
        );
        setMessage(`Created ${res.policy.policy_id} (Bundle ${res.new_policy_version})`);
      } else if (editing) {
        const res = await api.updatePolicy(
          editing.policy_id,
          {
            name: formName,
            severity: formSeverity,
            description: formDescription,
            recommended_action: formAction,
            patterns: formPattern ? [formPattern, ...editing.patterns.slice(1)] : editing.patterns,
          },
          user.token
        );
        setMessage(`Updated ${res.policy.policy_id} (Bundle ${res.new_policy_version})`);
      }
      setCreating(false);
      setEditing(null);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save policy");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-[#17191A] tracking-tight">
            Policies
          </h1>
          <p className="text-sm text-[#777D79] mt-0.5">
            Active Policy Bundle:{" "}
            <span className="font-mono font-semibold text-[#17191A]">
              {activeVersion}
            </span>{" "}
            · Deterministic safety rules
          </p>
        </div>
        <button
          onClick={openCreate}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-full bg-[#17191A] hover:bg-[#2a2d2f] text-white font-semibold text-xs"
        >
          <Plus className="w-4 h-4 text-[#DFFF65]" />
          New Policy Rule
        </button>
      </div>

      {message && (
        <div className="p-3.5 rounded-2xl bg-[#DFFF65] border border-[#cde856] text-xs font-medium text-[#17191A]">
          {message}
        </div>
      )}
      {error && (
        <div className="p-3.5 rounded-2xl bg-rose-50 border border-rose-200 text-xs text-rose-700">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-3">
          {loading ? (
            <div className="vox-card p-6 text-xs text-[#777D79]">
              Loading policy rules...
            </div>
          ) : (
            policies.map((pol) => (
              <div key={pol.policy_id} className="vox-card p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    <div className="w-8 h-8 rounded-xl bg-[#F3F5F2] border border-[#E7EAE6] flex items-center justify-center">
                      <Shield className="w-4 h-4 text-[#17191A]" />
                    </div>
                    <span className="font-mono text-xs font-semibold text-[#17191A]">
                      {pol.policy_id}
                    </span>
                    <span className="text-sm font-semibold text-[#17191A]">
                      {pol.name}
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <SeverityBadge level={pol.severity} />
                    <span
                      className={`text-[11px] px-2.5 py-0.5 rounded-full border font-mono ${
                        pol.is_active
                          ? "bg-[#F2FBC8] text-[#17191A] border-[#D9EF7D]"
                          : "bg-[#F3F5F2] text-[#777D79] border-[#E7EAE6]"
                      }`}
                    >
                      {pol.is_active ? "ACTIVE" : "INACTIVE"}
                    </span>
                  </div>
                </div>

                <p className="text-xs text-[#777D79] leading-relaxed">
                  {pol.description}
                </p>

                <div className="flex flex-wrap items-center justify-between gap-2 pt-3 border-t border-[#E7EAE6] text-[11px] text-[#777D79]">
                  <div className="flex items-center gap-3 font-mono">
                    <span>rev v{pol.version}</span>
                    <span>target: {pol.speaker_target}</span>
                    {pol.is_deterministic_critical && (
                      <span className="px-2 py-0.5 rounded-full bg-[#17191A] text-[#DFFF65] font-sans font-medium">
                        Invariant-2 Locked
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => openEdit(pol)}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full bg-[#F3F5F2] hover:bg-[#ECEFE9] text-[#17191A] font-medium border border-[#E7EAE6]"
                    >
                      <Edit3 className="w-3 h-3" />
                      Edit
                    </button>
                    <button
                      onClick={() => toggleActive(pol)}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full bg-[#F3F5F2] hover:bg-[#DFFF65] text-[#17191A] font-medium border border-[#E7EAE6]"
                    >
                      <Power className="w-3 h-3" />
                      {pol.is_active ? "Deactivate" : "Activate"}
                    </button>
                  </div>
                </div>
              </div>
            ))
          )}
        </div>

        {/* Version History */}
        <div className="vox-card p-5 space-y-4 h-fit">
          <div className="flex items-center gap-2">
            <History className="w-4 h-4 text-[#17191A]" />
            <h2 className="text-sm font-semibold text-[#17191A]">
              Policy Version History
            </h2>
          </div>
          <div className="space-y-3">
            {versions.map((v) => (
              <div
                key={v.version_tag}
                className="p-3.5 rounded-2xl bg-[#F3F5F2] border border-[#E7EAE6] text-xs space-y-1"
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono font-semibold text-[#17191A]">
                    {v.version_tag}
                  </span>
                  <span className="text-[11px] text-[#777D79]">
                    {v.policy_count} rules
                  </span>
                </div>
                <div className="text-[#17191A]">{v.change_summary}</div>
                <div className="text-[11px] text-[#777D79]">
                  by {v.changed_by} ·{" "}
                  {v.created_at ? new Date(v.created_at).toLocaleString() : ""}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Create / Edit Modal */}
      {(creating || editing) && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#17191A]/40 backdrop-blur-sm p-4">
          <form
            onSubmit={saveForm}
            className="vox-card w-full max-w-lg p-6 space-y-4"
          >
            <h2 className="text-base font-semibold text-[#17191A]">
              {creating ? "Create Policy Rule" : `Edit Policy ${editing?.policy_id}`}
            </h2>

            <div className="grid grid-cols-2 gap-3 text-xs">
              <div>
                <label className="block text-[#17191A] font-medium mb-1">Policy ID</label>
                <input
                  value={formPolicyId}
                  onChange={(e) => setFormPolicyId(e.target.value)}
                  disabled={!creating}
                  required
                  className="w-full px-3.5 py-2 rounded-2xl bg-[#F3F5F2] border border-[#E7EAE6] text-[#17191A] disabled:opacity-60"
                />
              </div>
              <div>
                <label className="block text-[#17191A] font-medium mb-1">Severity</label>
                <select
                  value={formSeverity}
                  onChange={(e) =>
                    setFormSeverity(e.target.value as "CRITICAL" | "HIGH" | "MEDIUM" | "LOW")
                  }
                  className="w-full px-3.5 py-2 rounded-2xl bg-[#F3F5F2] border border-[#E7EAE6] text-[#17191A]"
                >
                  <option value="CRITICAL">CRITICAL</option>
                  <option value="HIGH">HIGH</option>
                  <option value="MEDIUM">MEDIUM</option>
                  <option value="LOW">LOW</option>
                </select>
              </div>
            </div>

            <div className="text-xs">
              <label className="block text-[#17191A] font-medium mb-1">Policy Name</label>
              <input
                value={formName}
                onChange={(e) => setFormName(e.target.value)}
                required
                className="w-full px-3.5 py-2 rounded-2xl bg-[#F3F5F2] border border-[#E7EAE6] text-[#17191A]"
              />
            </div>

            {creating && (
              <div className="text-xs">
                <label className="block text-[#17191A] font-medium mb-1">Category</label>
                <input
                  value={formCategory}
                  onChange={(e) => setFormCategory(e.target.value)}
                  required
                  className="w-full px-3.5 py-2 rounded-2xl bg-[#F3F5F2] border border-[#E7EAE6] text-[#17191A]"
                />
              </div>
            )}

            <div className="text-xs">
              <label className="block text-[#17191A] font-medium mb-1">Description</label>
              <textarea
                rows={2}
                value={formDescription}
                onChange={(e) => setFormDescription(e.target.value)}
                required
                className="w-full px-3.5 py-2 rounded-2xl bg-[#F3F5F2] border border-[#E7EAE6] text-[#17191A]"
              />
            </div>

            <div className="text-xs">
              <label className="block text-[#17191A] font-medium mb-1">
                Primary Regex Pattern
              </label>
              <input
                value={formPattern}
                onChange={(e) => setFormPattern(e.target.value)}
                placeholder="(?i)\bguaranteed\s+profit\b"
                required
                className="w-full px-3.5 py-2 rounded-2xl bg-[#F3F5F2] border border-[#E7EAE6] font-mono text-[#17191A]"
              />
            </div>

            <div className="text-xs">
              <label className="block text-[#17191A] font-medium mb-1">
                Recommended Action
              </label>
              <input
                value={formAction}
                onChange={(e) => setFormAction(e.target.value)}
                required
                className="w-full px-3.5 py-2 rounded-2xl bg-[#F3F5F2] border border-[#E7EAE6] text-[#17191A]"
              />
            </div>

            {creating && (
              <label className="flex items-center gap-2 text-xs text-[#17191A]">
                <input
                  type="checkbox"
                  checked={formCritLock}
                  onChange={(e) => setFormCritLock(e.target.checked)}
                />
                Enforce Invariant 2 (cannot be overridden by LLM)
              </label>
            )}

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => {
                  setCreating(false);
                  setEditing(null);
                }}
                className="px-4 py-2 rounded-full bg-[#ECEFE9] text-xs font-medium text-[#17191A]"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="px-4 py-2 rounded-full bg-[#17191A] hover:bg-[#2a2d2f] text-xs font-semibold text-[#DFFF65]"
              >
                Save & Version
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
