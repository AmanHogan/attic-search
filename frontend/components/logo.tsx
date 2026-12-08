import { cn } from "@/lib/utils";

/**
 * The app mark, in the same family as the kubenex logo: a hexagon of nodes (the cluster)
 * with a search lens inside. Drawn in the current text color, so it's white on the black
 * sidebar and black on a light background.
 */
export function Logo({ className }: { className?: string }) {
  const corners = [
    [16, 3.5],
    [26.8, 9.75],
    [26.8, 22.25],
    [16, 28.5],
    [5.2, 22.25],
    [5.2, 9.75],
  ];
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true" className={cn("size-8 shrink-0", className)}>
      <polygon
        points={corners.map(([x, y]) => `${x},${y}`).join(" ")}
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinejoin="round"
        opacity="0.55"
      />
      {corners.map(([x, y]) => (
        <circle key={`${x},${y}`} cx={x} cy={y} r="1.9" fill="currentColor" />
      ))}
      <g fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
        <circle cx="15.2" cy="15.2" r="3.6" />
        <path d="m17.8 17.8 2.8 2.8" />
      </g>
    </svg>
  );
}
