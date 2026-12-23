import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

export function Page({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <div className={cn("mx-auto w-full max-w-7xl space-y-5 px-4 py-5 sm:px-6 sm:py-6", className)}>
      {children}
    </div>
  );
}
