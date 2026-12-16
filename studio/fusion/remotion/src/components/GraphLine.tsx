import React from "react";
import {Cut, Palette} from "../data";
import {abs, el, lin, mo, prog} from "../util";

const PTS: [number, number][] = [[30, 40], [90, 70], [150, 60], [210, 110], [270, 95], [330, 150], [390, 140],
  [450, 200], [510, 185], [570, 250], [630, 240], [690, 300], [730, 315]];

/** C2 우하향 폴리라인. 축·눈금 숫자 없음. 진행률 p 까지만 그리고 머리점이 끝을 따라간다. */
export const GraphLine: React.FC<{cut: Cut; frame: number; pal: Palette}> = ({cut, frame, pal}) => {
  const card = el(cut, "graph_card");
  const p = prog(frame, mo(cut, "graph_draw"));
  const seg = PTS.slice(1).map((pt, i) => Math.hypot(pt[0] - PTS[i][0], pt[1] - PTS[i][1]));
  const total = seg.reduce((a, b) => a + b, 0);
  let want = total * p, acc = 0;
  const drawn: [number, number][] = [PTS[0]];
  for (let i = 0; i < seg.length; i++) {
    if (want >= acc + seg[i]) { drawn.push(PTS[i + 1]); acc += seg[i]; continue; }
    const t = (want - acc) / seg[i];
    drawn.push([PTS[i][0] + (PTS[i + 1][0] - PTS[i][0]) * t, PTS[i][1] + (PTS[i + 1][1] - PTS[i][1]) * t]);
    break;
  }
  const head = drawn[drawn.length - 1];
  const ringM = mo(cut, "landing_ring");
  const rp = lin(frame, ringM.at as number, (ringM.at as number) + 12);
  return (
    <div style={{...abs(card.rect!), background: "rgba(11,11,18,0.5)", border: `3px solid rgba(243,234,214,0.5)`, borderRadius: 18}}>
      <svg width={card.rect![2]} height={card.rect![3]} style={{position: "absolute", left: -3, top: -3}}>
        {drawn.length > 1 && (
          <polygon fill="rgba(243,234,214,0.13)"
                   points={[...drawn, [head[0], card.rect![3]], [drawn[0][0], card.rect![3]]].map((p) => p.join(",")).join(" ")} />
        )}
        <polyline points={drawn.map((d) => d.join(",")).join(" ")} fill="none" stroke={card.line.color}
                  strokeWidth={card.line.width} strokeLinecap="round" strokeLinejoin="round" />
        {p > 0 && <circle cx={head[0]} cy={head[1]} r={13} fill={pal.cream} stroke={pal.ink} strokeWidth={4} />}
        {frame >= (ringM.at as number) && rp < 1 && (
          <circle cx={head[0]} cy={head[1]} r={13 + 40 * rp} fill="none" stroke={pal.red} strokeWidth={6} opacity={1 - rp} />
        )}
      </svg>
    </div>
  );
};
