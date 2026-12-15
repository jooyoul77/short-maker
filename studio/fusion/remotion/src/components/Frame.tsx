import React from "react";
import {Img, staticFile} from "remotion";
import {Cut, Props} from "../data";
import {Rail} from "./Rail";
import {FONT, abs, el, hasEl, lin, prog, mo} from "../util";

type FP = {cut: Cut; idx: number; frame: number; props: Props; children: React.ReactNode};

export const Frame: React.FC<FP> = ({cut, idx, frame, props, children}) => {
  const pal = props.style.palette;
  const [s, e] = cut.frames;
  const dis = props.format.transition.frames;
  const nextStart = props.cuts[idx + 1]?.frames[0];
  if (frame < s || (nextStart !== undefined && frame >= nextStart + dis)) return null;
  const opacity = idx === 0 ? 1 : lin(frame, s, s + dis);
  const [k0, k1] = cut.background.kenburns;
  const scale = lin(frame, s, e - 1, k0, k1);
  // C1 종이 끓음: 2프레임 주기로 배경이 1.5px 오간다
  const boil = cut.motion.find((m) => m.id === "paper_boil");
  const jit = boil ? (Math.floor(frame / (boil.period_frames || 2)) % 2 === 0 ? 1.5 : -1.5) : 0;
  const scrim = cut.background.scrim;
  const chi = el(cut, "chiron");
  const settle = cut.motion.find((m) => m.id === "chiron_settle");
  const cp = settle ? prog(frame, settle) : 1;
  return (
    <div style={{position: "absolute", inset: 0, opacity, overflow: "hidden"}}>
      <Img src={staticFile(props.assets[cut.background.asset])}
           style={{position: "absolute", left: 0, top: 0, width: 1920, height: 1080, transform: `translate(${jit}px,${jit}px) scale(${scale})`}} />
      {scrim && (
        <div style={{position: "absolute", inset: 0, background: scrim.color, opacity: scrim.opacity}} />
      )}
      {scrim?.bottom_gradient && (
        <div style={{position: "absolute", left: 0, top: 540, width: 1920, height: 540,
                     background: "linear-gradient(to bottom, rgba(11,11,18,0), rgba(11,11,18,0.7))"}} />
      )}
      {children}
      <div style={{position: "absolute", left: 0, top: 980, width: 1920, height: 84, background: "rgba(12,8,48,0.82)"}} />
      <div style={{...abs(chi.rect!), color: chi.color, fontFamily: FONT, fontWeight: 700, fontSize: chi.font,
                   lineHeight: `${chi.rect![3]}px`, whiteSpace: "nowrap", opacity: 0.6 + 0.4 * cp, transform: `translateY(${8 * (1 - cp)}px)`}}>
        {chi.text}
      </div>
      {hasEl(cut, "rail") && <Rail cut={cut} frame={frame} pal={pal} size={props.style.type_scale_px.rail_label} />}
    </div>
  );
};
