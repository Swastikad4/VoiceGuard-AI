import { useState } from "react";
import { Lock, X } from "lucide-react";
import { api } from "../api/client";
import type { AuthUser } from "../types";

interface LoginModalProps {
  open: boolean;
  onClose: () => void;
  onAuthenticated: (user: AuthUser) => void;
}

export function LoginModal({ open, onClose, onAuthenticated }: LoginModalProps) {
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("VoiceGuardAdmin!2026");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const user = await api.login(username, password);
      onAuthenticated(user);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#17191A]/40 backdrop-blur-sm p-4">
      <div className="vox-card w-full max-w-md p-6 space-y-5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-[#ECEFE9] flex items-center justify-center">
              <Lock className="w-4 h-4 text-[#17191A]" />
            </div>
            <h2 className="text-lg font-semibold text-[#17191A]">
              Sign in to VoiceGuard AI
            </h2>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-full text-[#777D79] hover:bg-[#ECEFE9] hover:text-[#17191A]"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <p className="text-xs text-[#777D79] leading-relaxed">
          Authenticate as <span className="font-semibold text-[#17191A]">reviewer</span> to triage violations or{" "}
          <span className="font-semibold text-[#17191A]">admin</span> to manage safety policies.
        </p>

        {error && (
          <div className="p-3 rounded-2xl bg-rose-50 border border-rose-200 text-xs text-rose-700">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-[#17191A] mb-1.5">
              Username
            </label>
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full px-3.5 py-2.5 rounded-2xl bg-[#F3F5F2] border border-[#E7EAE6] text-sm text-[#17191A] focus:outline-none focus:border-[#17191A]"
              required
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-[#17191A] mb-1.5">
              Password
            </label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full px-3.5 py-2.5 rounded-2xl bg-[#F3F5F2] border border-[#E7EAE6] text-sm text-[#17191A] focus:outline-none focus:border-[#17191A]"
              required
            />
          </div>

          <div className="flex gap-2 text-[11px]">
            <button
              type="button"
              onClick={() => {
                setUsername("admin");
                setPassword("VoiceGuardAdmin!2026");
              }}
              className="px-3 py-1.5 rounded-full bg-[#ECEFE9] text-[#17191A] font-medium hover:bg-[#DFFF65] transition-colors"
            >
              Demo Admin
            </button>
            <button
              type="button"
              onClick={() => {
                setUsername("reviewer");
                setPassword("VoiceGuardReviewer!2026");
              }}
              className="px-3 py-1.5 rounded-full bg-[#ECEFE9] text-[#17191A] font-medium hover:bg-[#DFFF65] transition-colors"
            >
              Demo Reviewer
            </button>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 rounded-full bg-[#17191A] hover:bg-[#2a2d2f] text-white font-semibold text-sm transition-colors disabled:opacity-50"
          >
            {loading ? "Signing In..." : "Sign In"}
          </button>
        </form>
      </div>
    </div>
  );
}
