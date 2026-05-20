"use client";

import { useEffect } from "react";

export function BackgroundEffects() {
  // RAF-throttled mouse tracker — sets --mx and --my on body for body::after gradient
  useEffect(() => {
    let rafId: number | null = null;
    let lastX = 0;
    let lastY = 0;

    const onMove = (e: MouseEvent) => {
      lastX = e.clientX;
      lastY = e.clientY;
      if (rafId !== null) return;
      rafId = requestAnimationFrame(() => {
        document.body.style.setProperty("--mx", `${lastX}px`);
        document.body.style.setProperty("--my", `${lastY}px`);
        rafId = null;
      });
    };

    document.addEventListener("mousemove", onMove);
    return () => {
      document.removeEventListener("mousemove", onMove);
      if (rafId !== null) cancelAnimationFrame(rafId);
    };
  }, []);

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        pointerEvents: "none",
        zIndex: -1,
        overflow: "hidden",
        background: "#000814",
      }}
    >
      {/* Orb 1 — Fox Blue, top-right */}
      <div
        style={{
          position: "absolute",
          width: 520,
          height: 520,
          top: -160,
          right: -140,
          borderRadius: "50%",
          background: "radial-gradient(circle, rgba(0,57,152,0.4), transparent 60%)",
          opacity: 0.5,
          animation: "drift1 22s ease-in-out infinite alternate",
        }}
      />
      {/* Orb 2 — Fox Crimson, bottom-left */}
      <div
        style={{
          position: "absolute",
          width: 460,
          height: 460,
          bottom: -120,
          left: "18%",
          borderRadius: "50%",
          background: "radial-gradient(circle, rgba(194,0,23,0.25), transparent 60%)",
          opacity: 0.5,
          animation: "drift2 26s ease-in-out infinite alternate",
        }}
      />
      {/* Orb 3 — Fox Blue, mid-left */}
      <div
        style={{
          position: "absolute",
          width: 360,
          height: 360,
          top: "38%",
          left: -120,
          borderRadius: "50%",
          background: "radial-gradient(circle, rgba(0,57,152,0.2), transparent 60%)",
          opacity: 0.5,
          animation: "drift3 30s ease-in-out infinite alternate",
        }}
      />
    </div>
  );
}
