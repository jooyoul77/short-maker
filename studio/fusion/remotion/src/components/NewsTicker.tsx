import React from "react";
import {FONT} from "../util";

export const NewsTicker: React.FC<{text: string; frame: number; speed: number; size: number}> = ({text, frame, speed, size}) => {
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
        background: "rgba(15,23,35,0.92)",
        borderTop: "2px solid rgba(243,234,214,0.30)",
        boxSizing: "border-box",
      }}
    >
      <div
        style={{
          position: "absolute",
          left: 0,
          top: 0,
          whiteSpace: "nowrap",
          fontFamily: FONT,
          fontSize: size,
          color: "#f2f6fb",
          lineHeight: "52px",
          transform: `translateX(${-((speed * frame) % W)}px)`,
        }}
      >
        {unit}{unit}{unit}
      </div>
    </div>
  );
};