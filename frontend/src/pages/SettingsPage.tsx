import { useEffect, useState } from "react";
import { Lock, Server, ShieldCheck } from "lucide-react";
import { api } from "../api/client";
import type { SafeSettings } from "../types";

export function SettingsPage() {
  const [settings, setSettings] = useState<SafeSettings | null>(null);

  useEffect(() => {
    api.getSettings().then(setSettings).catch(() => {});
  }, []);

  if (!settings) {
    return <div className="p-8 text-sm text-[#777D79]">Loading system settings...</div>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-[#17191A] tracking-tight">
          Settings
        </h1>
        <p className="text-sm text-[#777D79] mt-0.5">
          Runtime configuration and environment status. API secrets are masked and never exposed to the UI.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="vox-card p-6 space-y-4">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-[#F3F5F2] border border-[#E7EAE6] flex items-center justify-center">
              <ShieldCheck className="w-4 h-4 text-[#17191A]" />
            </div>
            <h2 className="text-sm font-semibold text-[#17191A]">
              Safety Evaluation Engine
            </h2>
          </div>
          <div className="space-y-3 text-xs">
            <div className="flex justify-between py-2 border-b border-[#E7EAE6]">
              <span className="text-[#777D79]">Evaluation Mode</span>
              <span className="font-mono font-semibold text-[#17191A] uppercase px-2.5 py-0.5 rounded-full bg-[#DFFF65]">
                {settings.evaluation_mode}
              </span>
            </div>
            <div className="flex justify-between py-2 border-b border-[#E7EAE6]">
              <span className="text-[#777D79]">LLM Provider</span>
              <span className="font-mono text-[#17191A]">{settings.llm_provider}</span>
            </div>
            <div className="flex justify-between py-2 border-b border-[#E7EAE6]">
              <span className="text-[#777D79]">Configured Model</span>
              <span className="font-mono text-[#17191A]">{settings.openai_model}</span>
            </div>
            <div className="flex justify-between py-2 border-b border-[#E7EAE6]">
              <span className="text-[#777D79]">API Key Status</span>
              <span className="inline-flex items-center gap-1 font-mono text-[#17191A]">
                <Lock className="w-3 h-3" />
                {settings.openai_api_key_configured
                  ? "Configured (Masked)"
                  : "Not Set (Deterministic Active)"}
              </span>
            </div>
            <div className="flex justify-between py-2">
              <span className="text-[#777D79]">LLM Timeout</span>
              <span className="font-mono text-[#17191A]">
                {settings.llm_timeout_seconds}s
              </span>
            </div>
          </div>
        </div>

        <div className="vox-card p-6 space-y-4">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-[#F3F5F2] border border-[#E7EAE6] flex items-center justify-center">
              <Server className="w-4 h-4 text-[#17191A]" />
            </div>
            <h2 className="text-sm font-semibold text-[#17191A]">
              Infrastructure & Security Limits
            </h2>
          </div>
          <div className="space-y-3 text-xs">
            <div className="flex justify-between py-2 border-b border-[#E7EAE6]">
              <span className="text-[#777D79]">Environment</span>
              <span className="font-mono text-[#17191A]">{settings.app_env}</span>
            </div>
            <div className="flex justify-between py-2 border-b border-[#E7EAE6]">
              <span className="text-[#777D79]">Database Backend</span>
              <span className="font-mono text-[#17191A]">{settings.database_backend}</span>
            </div>
            <div className="flex justify-between py-2 border-b border-[#E7EAE6]">
              <span className="text-[#777D79]">Queue Backend</span>
              <span className="font-mono text-[#17191A]">
                {settings.queue_backend} ({settings.queue_healthy ? "healthy" : "degraded"})
              </span>
            </div>
            <div className="flex justify-between py-2 border-b border-[#E7EAE6]">
              <span className="text-[#777D79]">Worker Concurrency / Max Retries</span>
              <span className="font-mono text-[#17191A]">
                {settings.worker_concurrency} workers / {settings.queue_max_retries} retries
              </span>
            </div>
            <div className="flex justify-between py-2 border-b border-[#E7EAE6]">
              <span className="text-[#777D79]">Rate Limit</span>
              <span className="font-mono text-[#17191A]">
                {settings.rate_limit_requests_per_minute} req/min
              </span>
            </div>
            <div className="flex justify-between py-2">
              <span className="text-[#777D79]">Max Payload / Utterances</span>
              <span className="font-mono text-[#17191A]">
                {Math.round(settings.max_payload_bytes / 1024)} KB /{" "}
                {settings.max_utterances_per_call} turns
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
