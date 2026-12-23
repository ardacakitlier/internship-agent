/** I and O in one stroke width: "Intern" and "OS", and also input and output. */
export function Logo({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 20" className={className} aria-hidden focusable="false">
      <rect x="0" y="0" width="5" height="20" rx="2" fill="currentColor" />
      <circle cx="15.5" cy="10" r="7" fill="none" stroke="var(--accent)" strokeWidth="5" />
    </svg>
  );
}
