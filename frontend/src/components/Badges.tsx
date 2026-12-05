import type { ReviewStatus } from "../types";

export function SeverityBadge({ level }: { level: string }) {
  const normalized = (level || "SAFE").toUpperCase();
  const styles: Record<string, string> = {
    CRITICAL: "bg-[#17191A] text-[#DFFF65] border-[#17191A]",
    HIGH: "bg-rose-50 text-rose-700 border-rose-200",
    MEDIUM: "bg-amber-50 text-amber-800 border-amber-200",
    LOW: "bg-[#ECEFE9] text-[#17191A] border-[#D8DDD5]",
    SAFE: "bg-[#F2FBC8] text-[#17191A] border-[#D9EF7D]",
  };
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-semibold border tracking-wide ${
        styles[normalized] || styles.SAFE
      }`}
    >
      {normalized}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const normalized = (status || "PENDING").toUpperCase();
  const styles: Record<string, string> = {
    COMPLETED: "bg-[#F2FBC8] text-[#17191A] border-[#D9EF7D]",
    PROCESSING: "bg-[#ECEFE9] text-[#17191A] border-[#D8DDD5]",
    PENDING: "bg-white text-[#777D79] border-[#E7EAE6]",
    FAILED: "bg-rose-50 text-rose-700 border-rose-200",
    QUARANTINED: "bg-amber-50 text-amber-800 border-amber-200",
  };
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-medium border ${
        styles[normalized] || styles.PENDING
      }`}
    >
      {normalized}
    </span>
  );
}

export function ReviewBadge({ status }: { status: ReviewStatus }) {
  const styles: Record<ReviewStatus, string> = {
    OPEN: "bg-amber-50 text-amber-800 border-amber-200",
    CONFIRMED: "bg-[#17191A] text-[#DFFF65] border-[#17191A]",
    DISMISSED: "bg-[#ECEFE9] text-[#777D79] border-[#E7EAE6]",
  };
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-medium border ${styles[status]}`}
    >
      {status}
    </span>
  );
}
