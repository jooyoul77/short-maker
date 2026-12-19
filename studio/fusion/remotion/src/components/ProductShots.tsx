import React from "react";
import {AbsoluteFill, Freeze, Img, OffthreadVideo, Sequence, interpolate, staticFile, useCurrentFrame} from "remotion";

/**
 * 제품 쇼츠(product_short / focus_short) 기본 합성 컴포지션 `ProductShots`.
 * FFmpeg zoompan(정수 크롭 → 울렁거림)을 대체한다. CSS transform 은 서브픽셀 float 이라 떨림이 없다.
 * kb 의미는 구 ffmpeg.segment_args 와 동일: {z0,z1,move,pan,fx,fy}, 진행도 p 는 smoothstep.
 * 컷은 하드컷(자막·효과음 싱크가 컷 경계에 맞춰져 있어 전환 효과를 넣지 않는다).
 */
export type KB = {z0?: number; z1?: number; move?: string; pan?: number; fx?: number; fy?: number};
export type PShot =
  | {kind: "still"; src: string; frames: number; kb: KB}
  | {kind: "video"; src: string; frames: number; inFrame: number; playFrames: number};
export type ProductShotsProps = {width: number; height: number; fps: number; shots: PShot[]};

const smooth = (t: number) => interpolate(t, [0, 1], [0, 1], {easing: (x) => x * x * (3 - 2 * x)});
const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));

/** 현재 컷의 크롭 사각형 → CSS transform. 화면(W×H) 좌표계, transform-origin 0 0. */
export const kbTransform = (kb: KB, frame: number, frames: number, W: number, H: number) => {
  const n = Math.max(frames - 1, 1);
  const p = smooth(clamp(frame / n, 0, 1));
  const z0 = kb.z0 ?? 1;
  const z1 = kb.z1 ?? 1.08;
  const z = z0 + (z1 - z0) * p;
  const cw = W / z;
  const ch = H / z;
  let x = (W - cw) / 2;
  let y = (H - ch) / 2;
  const a = kb.pan ?? 0.05;
  const sgn = ({pan_left: -1, pan_right: 1, pan_up: -1, pan_down: 1} as Record<string, number>)[kb.move ?? ""] ?? 0;
  if (kb.fx !== undefined || kb.fy !== undefined) {
    x = W * (kb.fx ?? 0.5) - cw / 2;
    y = H * (kb.fy ?? 0.5) - ch / 2;
  } else if (kb.move === "pan_left" || kb.move === "pan_right") {
    x += W * sgn * a * (p - 0.5);
  } else if (kb.move === "pan_up" || kb.move === "pan_down") {
    y += H * sgn * a * (p - 0.5);
  }
  x = clamp(x, 0, W - cw);
  y = clamp(y, 0, H - ch);
  return `scale(${z}) translate(${-x}px, ${-y}px)`;
};

const Still: React.FC<{src: string; frames: number; kb: KB; W: number; H: number; frame: number}> = ({src, frames, kb, W, H, frame}) => (
  <AbsoluteFill style={{overflow: "hidden", background: "#000"}}>
    <div style={{width: W, height: H, transformOrigin: "0 0", transform: kbTransform(kb, frame, frames, W, H), willChange: "transform"}}>
      <Img src={staticFile(src)} style={{width: W, height: H, objectFit: "cover"}} />
    </div>
  </AbsoluteFill>
);

const Clip: React.FC<{src: string; inFrame: number}> = ({src, inFrame}) => (
  <OffthreadVideo src={staticFile(src)} startFrom={inFrame} muted style={{width: "100%", height: "100%", objectFit: "cover"}} />
);

const StillSeq: React.FC<{shot: Extract<PShot, {kind: "still"}>; W: number; H: number}> = ({shot, W, H}) => {
  const f = useCurrentFrame(); // Sequence 안이라 컷 시작 기준 프레임
  return <Still src={shot.src} frames={shot.frames} kb={shot.kb} W={W} H={H} frame={f} />;
};

export const ProductShots: React.FC<ProductShotsProps> = ({width, height, shots}) => {
  let from = 0;
  return (
    <AbsoluteFill style={{background: "#000"}}>
      {shots.map((s, i) => {
        const start = from;
        from += s.frames;
        if (s.kind === "still") {
          return (
            <Sequence key={i} from={start} durationInFrames={s.frames}>
              <StillSeq shot={s} W={width} H={height} />
            </Sequence>
          );
        }
        const play = Math.max(1, Math.min(s.playFrames, s.frames));
        return (
          <Sequence key={i} from={start} durationInFrames={s.frames}>
            <Sequence from={0} durationInFrames={play}>
              <Clip src={s.src} inFrame={s.inFrame} />
            </Sequence>
            {s.frames > play ? (
              <Sequence from={play} durationInFrames={s.frames - play}>
                <Freeze frame={0}>
                  <Clip src={s.src} inFrame={s.inFrame + play - 1} />
                </Freeze>
              </Sequence>
            ) : null}
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};
