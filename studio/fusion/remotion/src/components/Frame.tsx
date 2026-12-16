import React from "react";
import {Img, staticFile} from "remotion";
import {Cut, Props} from "../data";
import {Rail} from "./Rail";
import {NewsPanel} from "./NewsPanel";
import {NewsTicker} from "./NewsTicker";
import {NewsChiron} from "./NewsChiron";
import {FONT, abs, el, hasEl, lin, prog, mo, skin} from "../util";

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
  const scrim = cut.background.scrim;
  const chi = el(cut, "chiron");
  const news = (props.style as any).news;
  const sk = skin(props);
  const settle = cut.motion.find((m) => m.id === "chiron_settle");
  const cp = settle ? prog(frame, settle) : 1;
  return (
    <div style={{position: "absolute", inset: 0, opacity, overflow: "hidden"}}>
      <Img src={staticFile(props.assets[cut.background.asset])}
           style={{position: "absolute", left: 0, top: 0, width: 1920, height: 1080, transform: `scale(${scale})`}} />
      {scrim && (
        <div style={{position: "absolute", inset: 0, background: scrim.color, opacity: scrim.opacity}} />
      )}
      {scrim?.bottom_gradient && (
        <div style={{position: "absolute", left: 0, top: 540, width: 1920, height: 540,
                     background: "linear-gradient(to bottom, rgba(11,11,18,0), rgba(11,11,18,0.7))"}} />
      )}
      {sk.scrim_extra > 0 && <div style={{position: "absolute", inset: 0, background: "rgba(4,10,22," + sk.scrim_extra + ")"}} />}
      {sk.top_gradient && <div style={{position: "absolute", left: 0, top: 0, width: 1920, height: 300, background: sk.top_gradient}} />}
      {cut.elements.filter((e) => e.kind === "news_panel").map((e) => <NewsPanel key={e.id} el={e} frame={frame} sk={sk} />)}
      {children}
      <NewsTicker text={news.ticker_items} speed={news.ticker_speed_px_per_frame} size={news.ticker_size} frame={frame} sk={sk} />
      <NewsChiron cut={cut} frame={frame} sk={sk} text={chi.text} size={chi.font} color={chi.color} settle={cp} />
      {hasEl(cut, "rail") && <Rail cut={cut} frame={frame} sk={sk} size={props.style.type_scale_px.rail_label} />}
    </div>
  );
};
