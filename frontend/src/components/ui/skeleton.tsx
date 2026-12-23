import { cn } from "@/lib/cn";

export function Skeleton({ className }: { className?: string }) {
  return (
    <span
      aria-hidden
      className={cn("block animate-pulse-soft rounded-md bg-selected", className)}
    />
  );
}

export function SkeletonRows({ count, className }: { count: number; className?: string }) {
  return Array.from({ length: count }, (_, index) => (
    <div key={index} className={cn("flex items-center gap-4 border-b px-4 py-3", className)}>
      <div className="grow space-y-2">
        <Skeleton className="h-3.5 w-2/5" />
        <Skeleton className="h-3 w-1/4" />
      </div>
      <Skeleton className="h-3.5 w-14" />
    </div>
  ));
}
