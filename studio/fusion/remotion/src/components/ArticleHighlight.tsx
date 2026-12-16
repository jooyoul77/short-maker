import React from "react";
import {Img, staticFile} from "remotion";
import {Cut, Props} from "../data";
import {abs, el, mo, prog} from "../util";

/** 기사 페이지: 밴드 → 헤드라인 → 본문(형광펜) → 출처. 모든 등장은 prog 단조 보간. */
export const ArticleHighlight: React.FC<{cut: Cut; frame: number; sk: Record<string, any>; props: Props}> = ({cut, frame, sk, props}) => {
  const a = el(cut, "article");
  const W = a.rect![2];
  const H = a.rect![3];

  const inM = mo(cut, "article_in");
  const zoomM = mo(cut, "article_zoom");
  const hlM = mo(cut, "hl_swipe");

  const zin = prog(frame, inM);
  const z = a.zoom[0] + (a.zoom[1] - a.zoom[0]) * prog(frame, zoomM);
  const ox = 60;
  const oy = 430;

  const head: string[] = Array.isArray(a.headline)
    ? a.headline
    : String(a.headline ?? "").split("\n");
  const paras: any[] = Array.isArray(a.paras) ? a.paras : [];
  const first: any[] = Array.isArray(paras[0]) ? paras[0] : [paras[0] ?? "", "", ""];

  return (
    <div
      style={{
        ...abs(a.rect!),
        overflow: "hidden",
        borderRadius: sk.panel_radius,
        border: `3px solid ${a.rule}`,
        background: a.paper,
        opacity: zin,
        transform: `translateX(${(1 - zin) * -26}px)`,
      }}
    >
      <div
        style={{
          width: W,
          height: H,
          background: a.paper,
          position: "relative",
          transform: `scale(${z}) translate(0px, ${(430 - oy) / z}px)`,
          transformOrigin: `${ox}px ${oy}px`,
        }}
      >
        <div
          style={{
            height: 88,
            boxSizing: "border-box",
            background: a.band,
            borderBottom: `6px solid ${a.rule}`,
            display: "flex",
            alignItems: "flex-start",
            justifyContent: "space-between",
          }}
        >
          <div style={{fontSize: 44, fontWeight: 700, color: "#fff", padding: "20px 0 0 32px"}}>{a.masthead}</div>
          <div style={{fontSize: 24, color: "#c9d6e6", padding: "26px 32px 0 0", marginRight: 32}}>{a.meta}</div>
        </div>

        <div style={{position: "absolute", top: 104, left: 0, right: 0, fontSize: a.headline_font ?? 46, fontWeight: 700, lineHeight: "52px", color: a.ink, padding: "0 64px"}}>
          <div>{head[0]}</div>
          <div>{head[1] ?? ""}</div>
        </div>

        {a.photo && (
          <>
            <div style={{position: "absolute", ...abs(a.photo.rect), overflow: "hidden", border: "2px solid #141a24", boxSizing: "border-box"}}>
              <Img src={staticFile(props.assets[a.photo.asset] ?? props.assets[cut.background.asset])}
                   style={{width: "100%", height: "100%", objectFit: "cover", objectPosition: "right center", transform: "scale(1.6)", transformOrigin: "100% 50%"}} />
            </div>
            <div style={{position: "absolute", top: 442, left: 0, right: 0, padding: "0 64px", fontSize: 20, color: a.muted}}>{a.photo.caption}</div>
          </>
        )}
        <div style={{position: "absolute", top: a.photo ? 470 : 224, left: 0, right: 0, padding: "0 64px"}}>
          {paras.map((p: any, i: number) => {
            if (i === 0) {
              return (
                <div
                  key={`p${i}`}
                  style={{fontSize: 26, lineHeight: "30px", color: a.ink, marginTop: 8}}
                >
                  {first[0]}
                  <span style={{position: "relative", whiteSpace: "pre-wrap"}}>
                    <span
                      style={{
                        position: "absolute",
                        left: -4,
                        right: -4,
                        top: "0.30em",
                        height: "0.60em",
                        background: a.hl,
                        opacity: 0.62,
                        transformOrigin: "left center",
                        transform: `scaleX(${prog(frame, hlM)})`,
                        zIndex: -1,
                      }}
                    />
                    {first[1]}
                  </span>
                  {first[2]}
                </div>
              );
            }
            return (
              <div
                key={`p${i}`}
                style={{fontSize: 26, lineHeight: "30px", color: a.ink, marginTop: 8}}
              >
                {p}
              </div>
            );
          })}
        </div>

        <div
          style={{
            position: "absolute",
            left: 64,
            right: 64,
            bottom: 22,
            borderTop: "2px solid #d9cdb4",
            paddingTop: 10,
            fontSize: 20,
            color: a.muted,
          }}
        >
          출처: 이데일리 · 원·엔 재정환율
        </div>
      </div>
    </div>
  );
};
