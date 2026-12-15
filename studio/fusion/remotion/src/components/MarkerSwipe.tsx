import React from "react";
import {Motion} from "../data";
import {prog} from "../util";

/** 앰버 마커 붓칠: 폭이 0→100% 로 자라는 불투명 막대(빛 번짐 없음). */
export const MarkerSwipe: React.FC<{frame: number; m: Motion; color: string; children: React.ReactNode}> = ({frame, m, color, children}) => {
  const p = prog(frame, m);
  return (
    <span style={{position: "relative", display: "inline-block"}}>
      <span style={{position: "absolute", left: -8, right: -8, top: "18%", bottom: "2%", background: color, borderRadius: 6,
                    transformOrigin: "left center", transform: `scaleX(${p})`}} />
      <span style={{position: "relative"}}>{children}</span>
    </span>
  );
};
