import React from "react";
import {Cut} from "../data";
import {FONT} from "../util";

export const NewsChiron: React.FC<{cut: Cut; frame: number; pal: Record<string, string>; text?: string; size: number; color: string; settle: number}> =
  ({cut, pal, text, size, color, settle}) => {
  const r = cut.elements.find((e) => e.id === "rail");
  const label: string = r?.labels?.[r.active] ?? "";
  const ab = {position: "absolute"} as React.CSSProperties;
  return (
    <>
      <div style={{...ab, left: 0, top: 970, width: 1920, height: 94,
                   background: "linear-gradient(to right, rgba(9,13,28,0.94), rgba(9,13,28,0.84))"}} />
      <div style={{...ab, left: 48, top: 1000, height: 44, padding: "0 16px", borderRadius: 6, background: "#e0261c", color: "#fff",
                   fontFamily: FONT, fontWeight: 700, fontSize: 30, lineHeight: "44px", whiteSpace: "nowrap"}}>{label}</div>
      <div style={{...ab, left: 168, top: 1000, width: 1680, height: 44, color, fontFamily: FONT, fontWeight: 700, fontSize: size,
                   lineHeight: "44px", whiteSpace: "nowrap", opacity: 0.6 + 0.4 * settle, transform: `translateY(${8 * (1 - settle)}px)`}}>{text}</div>
    </>
  );
};
