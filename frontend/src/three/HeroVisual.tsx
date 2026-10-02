import { useReducedMotion } from "framer-motion";
import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { useChartColors } from "@/hooks/useChartColors";
import { NetworkFallback } from "./NetworkFallback";

const IntelligenceCore = lazy(() => import("./IntelligenceCore"));

function canUseWebGL(): boolean {
  try {
    const canvas = document.createElement("canvas");
    return !!(window.WebGLRenderingContext && (canvas.getContext("webgl2") || canvas.getContext("webgl")));
  } catch {
    return false;
  }
}

/**
 * 3D only where it pays off: desktop-class devices with WebGL and no reduced-motion preference.
 * Everyone else gets the same diagram as lightweight SVG. Rendering pauses when off-screen.
 */
export function HeroVisual() {
  const reduce = useReducedMotion();
  const colors = useChartColors();
  const container = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(true);
  const [capable] = useState(() => {
    if (typeof window === "undefined") return false;
    const cores = navigator.hardwareConcurrency ?? 4;
    const wide = window.matchMedia("(min-width: 768px)").matches;
    return wide && cores >= 4 && canUseWebGL();
  });

  useEffect(() => {
    if (!container.current) return;
    const observer = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting), { threshold: 0.05 });
    observer.observe(container.current);
    return () => observer.disconnect();
  }, []);

  const use3d = capable && !reduce;
  return (
    <div ref={container} className="relative h-full w-full">
      {use3d ? (
        <Suspense fallback={<NetworkFallback animated={false} />}>
          <IntelligenceCore
            active={visible}
            palette={{ signal: colors.signalLine, ink: colors.ink, faint: colors.faint, ice: colors.ice, amber: colors.amber }}
          />
        </Suspense>
      ) : (
        <NetworkFallback animated={!reduce} />
      )}
    </div>
  );
}
