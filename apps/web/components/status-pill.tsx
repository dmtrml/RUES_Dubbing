import { CheckCircle2, CircleAlert, CircleDashed } from "lucide-react";

import { cn } from "@/lib/utils";

type StatusTone = "success" | "warning" | "neutral";

const toneClasses: Record<StatusTone, string> = {
  success: "border-[color-mix(in_srgb,var(--success)_35%,var(--border))] text-[var(--success)]",
  warning: "border-[color-mix(in_srgb,var(--warning)_35%,var(--border))] text-[var(--warning)]",
  neutral: "border-[var(--border)] text-[var(--muted)]",
};

const icons = {
  success: CheckCircle2,
  warning: CircleAlert,
  neutral: CircleDashed,
};

export function StatusPill({
  children,
  tone = "neutral",
}: {
  children: React.ReactNode;
  tone?: StatusTone;
}) {
  const Icon = icons[tone];

  return (
    <span
      className={cn(
        "inline-flex h-7 items-center gap-1.5 rounded-md border bg-[var(--surface)] px-2.5 text-xs font-medium",
        toneClasses[tone],
      )}
    >
      <Icon aria-hidden="true" className="size-3.5" />
      {children}
    </span>
  );
}

