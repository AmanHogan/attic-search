/**
 * Soft blue light off the top-right, bottom-right and bottom-left corners, the same glow as kubenex.
 * Place it inside a `relative isolate overflow-clip` container (clip, not hidden: a hidden one can still be scrolled sideways).
 */
export function PageGlow() {
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 -z-10">
      <div className="absolute -top-32 right-[-10%] size-[480px] rounded-full bg-blue-600/[0.08] blur-[120px] dark:bg-blue-500/[0.08]" />
      <div className="absolute right-[-10%] -bottom-32 size-[480px] rounded-full bg-blue-600/[0.08] blur-[120px] dark:bg-blue-500/[0.08]" />
      <div className="absolute left-[-10%] -bottom-32 size-[480px] rounded-full bg-blue-600/[0.08] blur-[120px] dark:bg-blue-500/[0.08]" />
    </div>
  );
}
