import React from "react";
import {FONT} from "../util";

export const NewsTicker: React.FC<{text: string; frame: number; speed: number; size: number; sk: Record<string, any>}> = ({text, frame, speed, size, sk}) => {
  const unit = text + " ".repeat(6);
  const W = unit.length * size * 0.62;
  
  return (
    <div
      style={{
        position: "absolute",
        left: 0,
        top: 916,
        width: 1920,
        height: 54,
        overflow: "hidden",
        background: sk.ticker_bg,
        borderTop: sk.ticker_border,
        boxSizing: "border-box",
      }}
    >
      {sk.ticker_flag && (
        <div style={{position: "absolute", left: 0, top: 0, width: 140, height: 54, background: sk.ticker_flag_bg, color: "#fff",
                     fontFamily: FONT, fontWeight: 700, fontSize: 30, lineHeight: "54px", textAlign: "center", zIndex: 2}}>{sk.ticker_flag}</div>
      )}
      <div
        style={{
          position: "absolute",
          left: 0,
          top: 0,
          whiteSpace: "nowrap",
          fontFamily: FONT,
          fontSize: size,
          color: sk.ticker_text,
          lineHeight: "52px",
          transform: `translateX(${-((speed * frame) % W)}px)`,
        }}
      >
        {unit}{unit}{unit}
      </div>
    </div>
  );
};