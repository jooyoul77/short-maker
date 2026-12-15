import React from "react";
import {Img, staticFile} from "remotion";
import {Props, Rect} from "../data";
import {abs, lin} from "../util";

type AP = {frame: number; props: Props; pose: string; rect: Rect; win: [number, number]; blinkAt?: number[]};

/** 앵커 캐릭터: 노출 구간(win) 안에서만 보인다. 없는 포즈는 pose_fallback 으로 대체, 깜빡임은 2프레임 세로 0.98 squish. */
export const Anchor: React.FC<AP> = ({frame, props, pose, rect, win, blinkAt = []}) => {
  if (frame < win[0] || frame >= win[1]) return null;
  const fb: Record<string, string> = props.anchor.pose_fallback || {};
  const real = fb[pose] ?? pose;
  const src = props.anchor[real];
  const pop = lin(frame, win[0], win[0] + 6);
  const blink = blinkAt.some((b) => frame >= b && frame < b + 2);
  return (
    <div style={{...abs(rect), opacity: pop, transform: `translateY(${(1 - pop) * 24}px)`}}>
      <Img src={staticFile(src)} style={{width: "100%", height: "100%", objectFit: "contain", objectPosition: "center bottom",
                                         transformOrigin: "center bottom", transform: `scaleY(${blink ? 0.98 : 1})`}} />
    </div>
  );
};
