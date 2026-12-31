export function SkeletonBlock({ className = '' }: { className?: string }) {
  return <div className={`skeleton-shimmer rounded-lg ${className}`} aria-hidden="true" />;
}

export function SkeletonOverview() {
  return (
    <div className="flex flex-col gap-6" aria-busy="true" aria-label="Loading workspace overview">
      <div className="bg-surface border border-line rounded-2xl p-6 shadow-card flex flex-col gap-3">
        <SkeletonBlock className="h-5 w-40" />
        <SkeletonBlock className="h-8 w-2/3" />
        <SkeletonBlock className="h-4 w-5/6" />
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="bg-surface border border-line rounded-xl p-5 shadow-card flex flex-col gap-3">
            <SkeletonBlock className="h-4 w-28" />
            <SkeletonBlock className="h-9 w-16" />
            <SkeletonBlock className="h-3 w-32" />
          </div>
        ))}
      </div>
    </div>
  );
}

export function SkeletonList({ rows = 4 }: { rows?: number }) {
  return (
    <div className="flex flex-col gap-3" aria-busy="true" aria-label="Loading items">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="bg-surface border border-line rounded-xl p-4 shadow-card flex flex-col gap-2.5">
          <div className="flex items-center justify-between">
            <SkeletonBlock className="h-4 w-24" />
            <SkeletonBlock className="h-5 w-20 rounded-full" />
          </div>
          <SkeletonBlock className="h-4 w-3/4" />
          <SkeletonBlock className="h-3 w-1/2" />
        </div>
      ))}
    </div>
  );
}
