import React from "react";
import {Cut} from "../data";
import {FONT, abs, el, lin} from "../util";

export const Rail: React.FC<{cut: Cut; frame: number; pal: Record<string, string>; size: number}> = ({cut, frame, pal, size}) => {
  const r = el(cut, "rail");
  const labels: string[] = r.labels;
  const active: number = r.active;
  const gap = 12;
  const w = (r.rect![2] - gap * (labels.length - 1)) / labels.length;
  const fill = lin(frame, cut.frames[0], cut.frames[1]);
  return (
    <div style={abs(r.rect!)}>
      {labels.map((t, i) => {
        const past = i < active, on = i === active;
        return (
          <div key={t} style={{
            position: "absolute", left: i * (w + gap), top: 0, width: w, height: r.rect![3], borderRadius: 8,
            background: on ? "#1f2d3f" : past ? "rgba(140,140,140,0.55)" : "rgba(243,234,214,0.12)",
            border: on || past ? "none" : `2px solid rgba(243,234,214,0.45)`,
            color: on ? pal.ink : past ? "#e6e6e6" : "rgba(243,234,214,0.7)",
            fontFamily: FONT, fontWeight: 700, fontSize: size, textAlign: "center", lineHeight: `${r.rect![3]}px`, overflow: "hidden",
          }}>
            {t}
            {on && <div style={{position: "absolute", left: 0, bottom: 0, height: 6, width: `${fill * 100}%`, background: pal.red}} />}
          </div>
        );
      })}
    </div>
  );
};
