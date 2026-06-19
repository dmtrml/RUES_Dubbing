import { FolderOpen, Plus, Settings } from "lucide-react";

import { ThemeToggle } from "@/components/theme-toggle";

const navItems = [
  { label: "Проекты", icon: FolderOpen, active: true },
  { label: "Новый проект", icon: Plus, active: false },
  { label: "Настройки", icon: Settings, active: false },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-[var(--background)] text-[var(--foreground)]">
      <div className="grid min-h-screen lg:grid-cols-[248px_1fr]">
        <aside className="border-b border-[var(--border)] bg-[var(--sidebar)] text-[var(--sidebar-foreground)] lg:border-b-0 lg:border-r">
          <div className="flex h-full flex-col gap-6 px-4 py-4">
            <div className="px-2">
              <div className="text-sm font-semibold">Dubbing MVP</div>
              <div className="mt-1 text-xs text-[var(--sidebar-muted)]">Локальная обработка</div>
            </div>

            <nav className="flex gap-2 overflow-x-auto lg:flex-col lg:overflow-visible">
              {navItems.map((item) => {
                const Icon = item.icon;

                return (
                  <button
                    className={[
                      "inline-flex h-10 shrink-0 items-center gap-2 rounded-md px-3 text-sm transition-colors",
                      item.active
                        ? "bg-white/12 text-white"
                        : "text-[var(--sidebar-muted)] hover:bg-white/8 hover:text-white",
                    ].join(" ")}
                    key={item.label}
                    type="button"
                  >
                    <Icon aria-hidden="true" className="size-4" />
                    {item.label}
                  </button>
                );
              })}
            </nav>

            <div className="mt-auto hidden rounded-md border border-white/10 bg-white/5 p-3 text-xs text-[var(--sidebar-muted)] lg:block">
              Phase 0.5: UI shell
            </div>
          </div>
        </aside>

        <div className="min-w-0">
          <header className="sticky top-0 z-10 border-b border-[var(--border)] bg-[var(--background)]/90 px-5 py-3 backdrop-blur">
            <div className="flex items-center justify-between gap-3">
              <div>
                <div className="text-sm font-medium">Проекты</div>
                <div className="text-xs text-[var(--muted)]">Русско-испанский дубляж интервью</div>
              </div>
              <ThemeToggle />
            </div>
          </header>

          {children}
        </div>
      </div>
    </div>
  );
}

