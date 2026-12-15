import React from "react";
import {Cut, Palette} from "../data";
import {FONT, abs, el, mo, outlined, prog} from "../util";
import {MarkerSwipe} from "./MarkerSwipe";

export const Headline: React.FC<{cut: Cut; frame: number; pal: Palette}> = ({cut, frame, pal}) => {
  const tag = el(cut, "tag"), l1 = el(cut, "headline_l1"), l2 = el(cut, "headline_l2"), hl = el(cut, "highlight");
  const pop = prog(frame, mo(cut, "tag_pop"));
  const rise = prog(frame, mo(cut, "headline_rise"));
  const line = (e: typeof l1, children: React.ReactNode, delay = 0) => (
    <div style={{...abs(e.rect!), color: e.color, fontFamily: FONT, fontWeight: 700, fontSize: e.font, lineHeight: `${e.rect![3]}px`,
                 whiteSpace: "nowrap", ...outlined(e.outline, pal.ink),
                 opacity: Math.min(1, rise * 1.4), transform: `translateY(${(1 - rise) * (28 + delay)}px)`}}>
      {children}
    </div>
  );
  const parts = (l2.text as string).split(hl.text as string);
  return (
    <>
      <div style={{...abs(tag.rect!), background: tag.bg, color: tag.fg, fontFamily: FONT, fontWeight: 700, fontSize: tag.font,
                   lineHeight: `${tag.rect![3]}px`, textAlign: "center", borderRadius: 10, transformOrigin: "left center",
                   transform: `scale(${pop})`}}>{tag.text}</div>
      {line(l1, l1.text)}
      {line(l2, <>{parts[0]}<MarkerSwipe frame={frame} m={mo(cut, "marker_swipe")} color={hl.color}>{hl.text}</MarkerSwipe>{parts[1]}</>, 6)}
    </>
  );
};
