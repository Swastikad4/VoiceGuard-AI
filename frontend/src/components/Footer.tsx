import { useEffect, useState } from "react";
import { ArrowUpRight, ShieldCheck } from "lucide-react";
import type { NavPage } from "./Sidebar";

interface FooterProps {
  onNavigate: (page: NavPage) => void;
}

export function Footer({ onNavigate }: FooterProps) {
  const [healthy, setHealthy] = useState<boolean | null>(null);

  useEffect(() => {
    let active = true;
    const check = async () => {
      try {
        const res = await fetch("/health");
        if (!active) return;
        setHealthy(res.ok);
      } catch {
        if (active) setHealthy(false);
      }
    };
    check();
    const timer = setInterval(check, 30000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  return (
    <footer className="mt-10 pt-4">
      <div className="vox-card px-5 py-4 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        {/* Brand & Live Status */}
        <div className="flex flex-wrap items-center gap-3">
          <div className="w-8 h-8 rounded-xl bg-[#17191A] flex items-center justify-center shrink-0">
            <ShieldCheck className="w-4 h-4 text-[#DFFF65]" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold text-[#17191A] tracking-tight">
                VoiceGuard AI
              </span>
              <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-[#F3F5F2] border border-[#E7EAE6] text-[10px] font-medium text-[#17191A]">
                <span
                  className={`w-1.5 h-1.5 rounded-full ${
                    healthy === null
                      ? "bg-[#777D79]"
                      : healthy
                      ? "bg-[#84B800]"
                      : "bg-rose-500"
                  }`}
                />
                {healthy === null
                  ? "Checking status"
                  : healthy
                  ? "All systems operational"
                  : "Service degraded"}
              </span>
            </div>
            <p className="text-[11px] text-[#777D79] mt-0.5">
              Autonomous AI voice agent safety & invariant verification
            </p>
          </div>
        </div>

        {/* Functional Quick Links */}
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          {(
            [
              { id: "dashboard", label: "Dashboard" },
              { id: "explorer", label: "Call Audits" },
              { id: "policies", label: "Policies" },
              { id: "health", label: "System Health" },
            ] as { id: NavPage; label: string }[]
          ).map((item) => (
            <button
              key={item.id}
              onClick={() => onNavigate(item.id)}
              className="px-3 py-1.5 rounded-full text-[#777D79] hover:text-[#17191A] hover:bg-[#F3F5F2] transition-colors font-medium"
            >
              {item.label}
            </button>
          ))}
          <a
            href="/docs"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full bg-[#F3F5F2] hover:bg-[#DFFF65] text-[#17191A] font-medium transition-colors"
          >
            API Docs
            <ArrowUpRight className="w-3 h-3" />
          </a>
        </div>

        {/* Version & Copyright */}
        <div className="text-[11px] text-[#777D79] font-mono md:text-right">
          v1.0.0 · © {new Date().getFullYear()} VoiceGuard AI
        </div>
      </div>
    </footer>
  );
}
