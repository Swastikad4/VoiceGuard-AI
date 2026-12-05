import { useState } from "react";
import { Footer } from "./components/Footer";
import { LoginModal } from "./components/LoginModal";
import { Sidebar, type NavPage } from "./components/Sidebar";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { CallAuditExplorer } from "./pages/CallAuditExplorer";
import { CallDetails } from "./pages/CallDetails";
import { ExecutiveDashboard } from "./pages/ExecutiveDashboard";
import { PolicyManagement } from "./pages/PolicyManagement";
import { SettingsPage } from "./pages/SettingsPage";
import { SystemHealthPage } from "./pages/SystemHealthPage";
import { ViolationManagement } from "./pages/ViolationManagement";
import type { AuthUser } from "./types";

export default function App() {
  const [page, setPage] = useState<NavPage>("dashboard");
  const [selectedCallId, setSelectedCallId] = useState<string | null>(null);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loginOpen, setLoginOpen] = useState(false);

  const openCall = (callId: string) => {
    setSelectedCallId(callId);
    setPage("details");
  };

  return (
    <div className="min-h-screen bg-[#F3F5F2] text-[#17191A] flex">
      <Sidebar
        activePage={page}
        onNavigate={(next) => setPage(next)}
        user={user}
        onOpenLogin={() => setLoginOpen(true)}
        onLogout={() => setUser(null)}
      />

      <div className="flex-1 min-w-0 flex flex-col min-h-screen">
        <main className="flex-1 w-full pt-20 lg:pt-7 pb-8 px-4 sm:px-6 lg:px-8 max-w-[1440px] mx-auto flex flex-col justify-between">
          <div>
            {page === "dashboard" && (
              <ExecutiveDashboard
                onOpenCall={openCall}
                onNavigate={(next) => setPage(next)}
              />
            )}
            {page === "explorer" && <CallAuditExplorer onOpenCall={openCall} />}
            {page === "details" && selectedCallId && (
              <CallDetails
                callId={selectedCallId}
                onBack={() => setPage("explorer")}
              />
            )}
            {page === "violations" && (
              <ViolationManagement
                user={user}
                onRequireLogin={() => setLoginOpen(true)}
                onOpenCall={openCall}
              />
            )}
            {page === "policies" && (
              <PolicyManagement
                user={user}
                onRequireLogin={() => setLoginOpen(true)}
              />
            )}
            {page === "analytics" && <AnalyticsPage onOpenCall={openCall} />}
            {page === "health" && <SystemHealthPage onOpenCall={openCall} />}
            {page === "settings" && <SettingsPage />}
          </div>

          <Footer onNavigate={(next) => setPage(next)} />
        </main>
      </div>

      <LoginModal
        open={loginOpen}
        onClose={() => setLoginOpen(false)}
        onAuthenticated={(u) => setUser(u)}
      />
    </div>
  );
}
