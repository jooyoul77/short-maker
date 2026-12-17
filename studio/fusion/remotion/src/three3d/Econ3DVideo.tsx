import React from "react";
import {AbsoluteFill, interpolate, useCurrentFrame} from "remotion";
import {EconStage3D} from "./EconStage3D";
import {DELTA, LAST_VALUE, NOTE, PALETTE, TAG, TITLE, fmt} from "./data";

export const Econ3DVideo: React.FC = () => {
  const frame = useCurrentFrame();
  const rise = interpolate(frame, [0, 26], [0, 1], {extrapolateRight: "clamp"});
  const pop = interpolate(frame, [150, 178], [0, 1], {extrapolateRight: "clamp"});
  const font = '"Malgun Gothic", "Noto Sans KR", sans-serif';

  return (
    <AbsoluteFill style={{backgroundColor: PALETTE.bg, fontFamily: font}}>
      <EconStage3D />
      <div
        style={{
          position: "absolute", left: 96, top: 74, padding: "10px 22px", borderRadius: 8,
          background: "rgba(245, 196, 81, 0.14)", color: PALETTE.accent,
          fontSize: 30, fontWeight: 700, letterSpacing: 1, opacity: rise,
        }}
      >
        {TAG}
      </div>
      <div
        style={{
          position: "absolute", left: 96, top: 150, color: PALETTE.ink, fontSize: 76,
          fontWeight: 800, opacity: rise, transform: `translateY(${(1 - rise) * 20}px)`,
        }}
      >
        {TITLE}
      </div>
      <div
        style={{
          position: "absolute", right: 96, top: 116, textAlign: "right", padding: "18px 26px",
          borderRadius: 14, background: "rgba(11, 18, 32, 0.82)",
          opacity: pop, transform: `translateY(${(1 - pop) * 26}px)`,
        }}
      >
        <div style={{color: PALETTE.dim, fontSize: 32, fontWeight: 700}}>오늘 종가</div>
        <div style={{color: PALETTE.accent, fontSize: 100, fontWeight: 800, lineHeight: "106px"}}>
          {fmt(LAST_VALUE)}원
        </div>
        <div style={{color: PALETTE.alert, fontSize: 40, fontWeight: 700}}>▲ {DELTA}원</div>
      </div>
      <div style={{position: "absolute", left: 96, bottom: 62, color: PALETTE.dim, fontSize: 26, fontWeight: 700}}>
        {NOTE}
      </div>
    </AbsoluteFill>
  );
};
