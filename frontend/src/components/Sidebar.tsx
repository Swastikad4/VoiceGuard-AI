import { useState } from "react";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  FileSearch,
  LayoutDashboard,
  LogIn,
  LogOut,
  Menu,
  Settings as SettingsIcon,
  Shield,
  ShieldCheck,
  X,
} from "lucide-react";
import type { AuthUser } from "../types";

export type NavPage =
  | "dashboard"
  | "explorer"
  | "details"
  | "violations"
  | "policies"
  | "analytics"
  | "health"
  | "settings";

interface SidebarProps {
  activePage: NavPage;
  onNavigate: (page: NavPage) => void;
  user: AuthUser | null;
  onOpenLogin: () => void;
  onLogout: () => void;
}

const NAV_ITEMS: { id: NavPage; label: string; icon: typeof LayoutDashboard }[] = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "explorer", label: "Call Audits", icon: FileSearch },
  { id: "violations", label: "Violations", icon: AlertTriangle },
  { id: "policies", label: "Policies", icon: Shield },
  { id: "analytics", label: "Analytics", icon: BarChart3 },
  { id: "health", label: "System Health", icon: Activity },
  { id: "settings", label: "Settings", icon: SettingsIcon },
];

export function Sidebar({
  activePage,
  onNavigate,
  user,
  onOpenLogin,
  onLogout,
}: SidebarProps) {
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleNav = (id: NavPage) => {
    onNavigate(id);
    setMobileOpen(false);
  };

  const navContent = (
    <div className="flex flex-col justify-between h-full py-5 px-3">
      <div className="space-y-6">
        {/* VoiceGuard AI Logo */}
        <div className="flex items-center gap-3 px-2.5">
          <div className="w-9 h-9 rounded-xl bg-[#242728] flex items-center justify-center shrink-0">
            <ShieldCheck className="w-5 h-5 text-[#DFFF65]" />
          </div>
          <span className="text-[15px] font-semibold text-white tracking-tight truncate">
            VoiceGuard AI
          </span>
        </div>

        {/* Navigation Links */}
        <nav className="space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive =
              activePage === item.id ||
              (activePage === "details" && item.id === "explorer");
            return (
              <button
                key={item.id}
                onClick={() => handleNav(item.id)}
                className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-2xl text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-[#DFFF65] text-[#17191A]"
                    : "text-white/75 hover:text-white hover:bg-white/10"
                }`}
              >
                <Icon
                  className={`w-[18px] h-[18px] shrink-0 ${
                    isActive ? "text-[#17191A]" : "text-white"
                  }`}
                  strokeWidth={1.85}
                />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      {/* Auth Control */}
      <div className="pt-4 border-t border-white/10">
        {user ? (
          <div className="p-2.5 rounded-2xl bg-white/5 space-y-2">
            <div className="flex items-center gap-2.5">
              <div className="w-7 h-7 rounded-full bg-[#DFFF65] text-[#17191A] font-semibold text-[11px] flex items-center justify-center shrink-0 uppercase">
                {user.username.slice(0, 2)}
              </div>
              <div className="min-w-0 flex-1">
                <div className="text-xs font-medium text-white truncate">
                  {user.username}
                </div>
                <div className="text-[10px] uppercase tracking-wider text-[#DFFF65] font-mono">
                  {user.role}
                </div>
              </div>
            </div>
            <button
              onClick={onLogout}
              className="w-full flex items-center justify-center gap-1.5 py-1.5 rounded-xl text-xs text-white/70 hover:text-white hover:bg-white/10 transition-colors"
            >
              <LogOut className="w-3.5 h-3.5" />
              Sign Out
            </button>
          </div>
        ) : (
          <button
            onClick={() => {
              onOpenLogin();
              setMobileOpen(false);
            }}
            className="w-full flex items-center gap-2.5 px-3.5 py-2.5 rounded-2xl text-xs font-medium text-white/80 hover:text-white hover:bg-white/10 transition-colors"
          >
            <LogIn className="w-4 h-4 text-[#DFFF65]" />
            <span>Sign In (RBAC)</span>
          </button>
        )}
      </div>
    </div>
  );

  return (
    <>
      {/* Mobile Top Bar */}
      <div className="lg:hidden fixed top-0 inset-x-0 z-40 h-14 bg-[#17191A] text-white px-4 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-xl bg-[#242728] flex items-center justify-center">
            <ShieldCheck className="w-4 h-4 text-[#DFFF65]" />
          </div>
          <span className="font-semibold text-sm tracking-tight">VoiceGuard AI</span>
        </div>
        <button
          onClick={() => setMobileOpen(!mobileOpen)}
          className="p-2 rounded-xl bg-white/10 text-white"
          aria-label="Toggle navigation"
        >
          {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
        </button>
      </div>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="lg:hidden fixed inset-0 z-40 flex">
          <div
            className="fixed inset-0 bg-black/40"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative w-64 bg-[#17191A] h-full z-50">
            {navContent}
          </aside>
        </div>
      )}

      {/* Desktop Charcoal Sidebar */}
      <aside className="hidden lg:block w-[224px] shrink-0 p-3">
        <div className="bg-[#17191A] rounded-[24px] h-[calc(100vh-1.5rem)] sticky top-3 shadow-soft">
          {navContent}
        </div>
      </aside>
    </>
  );
}
