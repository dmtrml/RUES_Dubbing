import { Check, Circle, Loader2 } from "lucide-react";

import { cn } from "@/lib/utils";

type PipelineStatus = "done" | "active" | "pending";

type PipelineStep = {
  label: string;
  status: PipelineStatus;
};

const statusCopy: Record<PipelineStatus, string> = {
  done: "Готово",
  active: "В работе",
  pending: "Ожидает",
};

export function PipelineSteps({ steps }: { steps: PipelineStep[] }) {
  return (
    <div className="grid gap-2 lg:grid-cols-7">
      {steps.map((step) => {
        const Icon = step.status === "done" ? Check : step.status === "active" ? Loader2 : Circle;

        return (
          <div
            className={cn(
              "min-h-24 rounded-md border bg-[var(--surface)] p-3 text-sm",
              step.status === "active"
                ? "border-[var(--accent)]"
                : "border-[var(--border)]",
            )}
            key={step.label}
          >
            <div className="flex items-center gap-2">
              <Icon
                aria-hidden="true"
                className={cn("size-4", step.status === "active" && "animate-spin")}
              />
              <div className="font-medium">{step.label}</div>
            </div>
            <div className="mt-3 text-xs text-[var(--muted)]">{statusCopy[step.status]}</div>
          </div>
        );
      })}
    </div>
  );
}

