import React from "react";
import {AbsoluteFill, useCurrentFrame} from "remotion";
import {Cut, Props} from "./data";
import {Frame} from "./components/Frame";
import {Headline} from "./components/Headline";
import {Anchor} from "./components/Anchor";
import {GraphLine} from "./components/GraphLine";
import {CompareTable} from "./components/CompareTable";
import {Diagram} from "./components/Diagram";
import {NewsStatRow} from "./components/NewsStatRow";
import {FONT, abs, el, hasEl, lin, mo, prog, skin} from "./util";

export const FusionVideo: React.FC<Props> = (props) => {
  const frame = useCurrentFrame();
  const pal = props.style.palette, fs = props.style.type_scale_px;
  const body = (cut: Cut) => {
    const win = cut.char_window as [number, number];
    switch (cut.type) {
      case "cartoon_hook": {
        const c = el(cut, "char");
        return <><Headline cut={cut} frame={frame} pal={pal} />
          <Anchor frame={frame} props={props} pose={c.pose} rect={c.rect!} win={win} blinkAt={mo(cut, "char_blink").at as number[]} /></>;
      }
      case "documentary": {
        const dt = el(cut, "date_label"), cl = el(cut, "callout_label"), cv = el(cut, "callout_value");
        const fade = prog(frame, mo(cut, "date_label_fade")), rise = prog(frame, mo(cut, "callout_rise"));
        const txt = (e: any, st: React.CSSProperties = {}) => (
          <div style={{...abs(e.rect), color: e.color, fontFamily: FONT, fontWeight: 700, fontSize: e.font, lineHeight: `${e.rect[3]}px`, whiteSpace: "nowrap", ...st}}>{e.text}</div>);
        return <>
          {txt(dt, {opacity: fade})}
          <GraphLine cut={cut} frame={frame} pal={pal} />
          {txt(cl, {opacity: rise})}
          {txt(cv, {opacity: rise, transform: `translateY(${(1 - rise) * 34}px)`})}
          {["ctx_note", "graph_note", "chart_note"].map((id) => {
            const n = prog(frame, mo(cut, "note_rise"));
            const e = el(cut, id);
            const band = e.bg ? {background: e.bg as string, borderRadius: 10, boxSizing: "border-box" as const, paddingLeft: 22} : {};
            return <React.Fragment key={id}>{txt(e, {opacity: n, transform: `translateY(${(1 - n) * 14}px)`, ...band})}</React.Fragment>;
          })}
          {hasEl(cut, "stat_row") && <NewsStatRow el={el(cut, "stat_row")} frame={frame} />}
        </>;
      }
      case "compare": {
        const sl = el(cut, "section_label"), c = el(cut, "char");
        return <>
          <div style={{...abs(sl.rect!), color: sl.color, fontFamily: FONT, fontWeight: 700, fontSize: sl.font, lineHeight: `${sl.rect![3]}px`}}>{sl.text}</div>
          <CompareTable cut={cut} frame={frame} pal={pal} fs={fs} />
          <Anchor frame={frame} props={props} pose={c.pose} rect={c.rect!} win={win} />
        </>;
      }
      default: {
        const c = el(cut, "char"), ch = mo(cut, "char_pose_change");
        const pose = frame >= (ch.at as number) ? (ch as any).to : (ch as any).from;
        return <><Diagram cut={cut} frame={frame} pal={pal} fs={fs} />
          <Anchor frame={frame} props={props} pose={pose} rect={c.rect!} win={win} /></>;
      }
    }
  };
  return (
    <AbsoluteFill style={{background: skin(props).bg}}>
      {props.cuts.map((cut, i) => (
        <Frame key={cut.id} cut={cut} idx={i} frame={frame} props={props}>{body(cut)}</Frame>
      ))}
    </AbsoluteFill>
  );
};
