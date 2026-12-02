/** DarkSpace mark: a planet crossed by an orbit ring. Uses currentColor. */
export function LogoMark({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="-3 -3 70 70" fill="none" aria-hidden="true">
      <circle cx="32" cy="32" r="16" stroke="currentColor" strokeWidth="4.5" />
      <path
        d="M12.5 44.5C5.5 49.5 3 54 5 56.5c4 4.6 21-2.2 37.6-15.2C59.2 28.3 66 14 61.9 9.6c-2-2.3-6.6-1.3-12.6 2.3"
        stroke="currentColor"
        strokeWidth="4.5"
        strokeLinecap="round"
      />
      <circle cx="51" cy="13" r="3" fill="currentColor" />
    </svg>
  );
}

export function Logo({ size = 26 }: { size?: number }) {
  return (
    <span className="logo">
      <LogoMark size={size} />
      <span className="logo-text">DarkSpace</span>
    </span>
  );
}
