import React from "react";
import {Cut} from "../data";
import {FONT, abs, el, lin} from "../util";

export const Rail: React.FC<{cut: Cut; frame: number; sk: Record<string, any>; size: number}> = ({cut, frame, sk, size}) => {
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
            background: on ? sk.rail_on_bg : past ? sk.rail_past_bg : sk.rail_future_bg,
            border: on ? sk.rail_on_border : past ? "none" : sk.rail_future_border, boxSizing: "border-box",
            color: on ? sk.rail_on_text : past ? sk.rail_past_text : sk.rail_future_text,
            fontFamily: FONT, fontWeight: 700, fontSize: size, textAlign: "center", lineHeight: `${r.rect![3]}px`, overflow: "hidden",
          }}>
            {t}
            {on && <div style={{position: "absolute", left: 0, bottom: 0, height: 6, width: `${fill * 100}%`, background: sk.rail_fill}} />}
          </div>
        );
      })}
    </div>
  );
};
