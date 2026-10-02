import { animate, useReducedMotion } from "framer-motion";
import { useEffect, useRef, useState } from "react";

/**
 * Counts up to `value` on mount (in sync with the gauge arc it usually sits in) and animates
 * between later values. Reduced-motion users see the final value immediately.
 */
export function AnimatedNumber({
  value,
  digits = 0,
  duration = 1.1,
  className,
  suffix = "",
}: {
  value: number;
  digits?: number;
  duration?: number;
  className?: string;
  suffix?: string;
}) {
  const reduce = useReducedMotion();
  const [display, setDisplay] = useState(reduce ? value : 0);
  const from = useRef(0);

  useEffect(() => {
    if (reduce) {
      setDisplay(value);
      from.current = value;
      return;
    }
    const controls = animate(from.current, value, {
      duration,
      ease: [0.16, 1, 0.3, 1],
      onUpdate: (latest) => setDisplay(latest),
    });
    from.current = value;
    return () => controls.stop();
  }, [value, duration, reduce]);

  return (
    <span className={className} aria-label={`${value.toFixed(digits)}${suffix}`}>
      <span aria-hidden>
        {display.toFixed(digits)}
        {suffix}
      </span>
    </span>
  );
}
