import React from "react";
import {Audio, Img, OffthreadVideo, Sequence, staticFile, useCurrentFrame, useVideoConfig} from "remotion";
import {FONT} from "../util";
import {EchartsSvg} from "./echartsSsr";
import {NewsDataViz, VIZ_KINDS} from "./NewsDataViz";
import {NewsChart, NewsProps, NewsShot, clamp01, fitHeadline, fitSize, ramp, shotAt, textWidth, transitionFrames} from "../storygenNews";

/**
 * StoryGenNews 표준 스킨 "cnn" — 방송 뉴스 포맷(레드/화이트/딥네이비) 로어서드·방송 그래픽·티커.
 * `renderer.skin === "cnn"` 일 때 StoryGenNews 가 이 컴포넌트로 넘긴다. 입력 계약(news_props_v1)은 그대로.
 * 로고·워드마크는 복제하지 않는다(브랜드 범퍼는 채널명 + 레드 블록으로 대체).
 */
export const CNN = {red: "#CC0000", white: "#FFFFFF", navy: "#0A1A2F", navy2: "#10284A", char: "#1A1A1A", gray: "#C9D1DC"};

/** "91.1%"·"+6.6%p"·"약 3.3조"·"41/45" 의 첫 숫자부만 0→목표로 보간. 범위(~)·파싱 실패는 원문 그대로. */
export const countUp = (text: string, p: number): string => {
  if (!text || /~/.test(text)) return text;
  const m = /([+\-−]?)(\d+(?:\.\d+)?)/.exec(text);
  if (!m) return text;
  const dec = (m[2].split(".")[1] || "").length;
  const v = parseFloat(m[2]) * clamp01(p);
  return text.slice(0, m.index) + m[1] + v.toFixed(dec) + text.slice(m.index + m[0].length);
};

const shadow = "0 3px 10px rgba(0,0,0,0.65)";


/** 코드 생성 "불타오르는 상승 시세판" 배경(실사 클립 대체). 결정적 의사난수 + 우상향 가격선 + 흐르는 종목 타일. */
const LiveBoard: React.FC<{frame: number; f0: number; W: number; H: number}> = ({frame, f0, W, H}) => {
  const t = Math.max(0, frame - f0);
  const rnd = (n: number) => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
  const N = 48;
  const prog = Math.min(1, t / 90);
  const pts = Array.from({length: N}, (_, i) => {
    const x = (i / (N - 1)) * W;
    const base = 1480 - (i / (N - 1)) * 780;
    return [x, base + (rnd(i) - 0.5) * 150 * (1 - i / (N * 1.4)) - Math.sin(i / 3 + t / 18) * 16] as [number, number];
  });
  const shown = Math.max(2, Math.ceil(N * prog));
  const line = pts.slice(0, shown).map((p) => p.join(",")).join(" ");
  const area = `0,${H} ${line} ${pts[shown - 1][0]},${H}`;
  const tiles = ["NASDAQ +1.92%", "S&P500 +1.46%", "DOW +1.23%", "VIX -14.03%", "ANTHROPIC +12.78%", "SOX +11.2%", "NDX 24,888.18", "CRWD +6%"];
  return (
    <div style={{position: "absolute", inset: 0, background: "radial-gradient(120% 70% at 50% 60%, #123a2a 0%, #0A1A2F 55%, #050E1B 100%)", overflow: "hidden"}}>
      <div style={{position: "absolute", inset: 0, backgroundImage: "linear-gradient(rgba(255,255,255,0.06) 2px, transparent 2px), linear-gradient(90deg, rgba(255,255,255,0.05) 2px, transparent 2px)", backgroundSize: "90px 90px"}} />
      <svg width={W} height={H} style={{position: "absolute", inset: 0}}>
        <defs>
          <linearGradient id="bf" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#2BFF88" stopOpacity="0.55" /><stop offset="1" stopColor="#2BFF88" stopOpacity="0" /></linearGradient>
          <filter id="glow"><feGaussianBlur stdDeviation="9" result="b" /><feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge></filter>
        </defs>
        <polygon points={area} fill="url(#bf)" />
        <polyline points={line} fill="none" stroke="#5CFFA6" strokeWidth={9} strokeLinejoin="round" filter="url(#glow)" />
        <circle cx={pts[shown - 1][0]} cy={pts[shown - 1][1]} r={20} fill="#FFFFFF" filter="url(#glow)" />
      </svg>
      {tiles.map((s, i) => {
        const row = i % 2;
        const dir = row % 2 ? -1 : 1;
        const x = ((i * 420 + dir * t * 5) % (W + 520) + (W + 520)) % (W + 520) - 420;
        return <div key={i} style={{position: "absolute", left: x, top: 196 + (i % 2) * 64, padding: "8px 22px", background: "rgba(10,26,47,0.8)", borderLeft: `8px solid ${s.includes("-") && !s.startsWith("VIX") ? CNN.red : "#2BFF88"}`, color: "#8DFFC0", fontFamily: FONT, fontSize: 34, fontWeight: 800, whiteSpace: "nowrap"}}>{s}</div>;
      })}
    </div>
  );
};

const Bg: React.FC<{shots: NewsShot[]; frame: number; props: NewsProps; W: number; H: number; tf: number}> = ({shots, frame, props, W, H, tf}) => (
  <>
    {shots.map((s, i) => {
      const [f0, f1] = s.frames;
      const op = i === 0 ? 1 : clamp01((frame - (f0 - tf)) / tf);
      if (op <= 0) return null;
      const rel = s.background?.asset ? props.assets?.[s.background.asset] ?? s.background.asset : null;
      if (s.background?.kind === "board") {
        return <div key={`${s.id}-b`} style={{position: "absolute", inset: 0, opacity: op}}><LiveBoard frame={frame} f0={f0} W={W} H={H} /></div>;
      }
      if (s.background?.kind === "video" && rel) {
        return (
          <Sequence key={`${s.id}-v`} from={f0} durationInFrames={Math.max(1, f1 - f0)} layout="none">
            <OffthreadVideo src={staticFile(rel)} muted style={{position: "absolute", left: 0, top: 0, width: W, height: H, objectFit: "cover"}} />
          </Sequence>
        );
      }
      if (s.layout === "data") {
        return (
          <div key={`${s.id}-${i}`} style={{position: "absolute", inset: 0, opacity: op, background: `radial-gradient(120% 70% at 50% 28%, ${CNN.navy2} 0%, ${CNN.navy} 62%, #050E1B 100%)`}}>
            {s.bgPhoto ? <Img src={staticFile(props.assets?.[s.bgPhoto] ?? s.bgPhoto)} style={{position: "absolute", left: 0, top: 0, width: W, height: H, objectFit: "cover", filter: "grayscale(0.75) contrast(1.05)", opacity: 0.42}} /> : null}
            <div style={{position: "absolute", inset: 0, background: s.bgPhoto ? "linear-gradient(180deg, rgba(10,26,47,0.55) 0%, rgba(10,26,47,0.72) 60%, rgba(5,14,27,0.9) 100%)" : "none"}} />
            <div style={{position: "absolute", inset: 0, backgroundImage: "linear-gradient(rgba(255,255,255,0.06) 2px, transparent 2px), linear-gradient(90deg, rgba(255,255,255,0.04) 2px, transparent 2px)", backgroundSize: "96px 96px"}} />
            <div style={{position: "absolute", left: 0, top: 0, width: 18, height: "100%", background: CNN.red}} />
          </div>
        );
      }
      const [k0, k1] = s.background?.kenburns || [1, 1.06];
      const t = clamp01((frame - f0) / Math.max(1, f1 - f0));
      return (
        <div key={`${s.id}-${i}`} style={{position: "absolute", inset: 0, opacity: op, overflow: "hidden"}}>
          {rel ? (
            <Img src={staticFile(rel)} style={{width: W, height: H, objectFit: "cover", objectPosition: "center 40%", transform: `scale(${k0 + (k1 - k0) * t})`}} />
          ) : (
            <div style={{width: W, height: H, background: CNN.navy}} />
          )}
        </div>
      );
    })}
  </>
);

/** 방송 그래픽 패널: 레드 헤더 + 네이비 본문. 막대는 가로형(1위 레드, 나머지 화이트), 선은 화이트 + 레드 끝점. */
const BroadcastChart: React.FC<{chart: NewsChart; x: number; y: number; w: number; h: number; local: number}> = ({chart, x, y, w, h, local}) => {
  const hdrH = 64;
  const bodyH = h - hdrH;
  const pad = 34;
  const series = chart.series;
  const max = Math.max(...series.map((s) => s.value), 0.0001);
  const panelA = ramp(local, 0, 8);
  const unit = chart.unit || "";
  const theme = {red: CNN.red, white: CNN.white, gray: CNN.gray, navy: CNN.navy, font: FONT};
  const body = VIZ_KINDS.includes(chart.kind) ? <NewsDataViz chart={chart} w={w} h={bodyH} g={ramp(local, 4, 34)} /> : <EchartsSvg kind={chart.kind as any} chart={chart} w={w} h={bodyH} g={ramp(local, 4, 34)} theme={theme} />;
  return (
    <div style={{position: "absolute", left: x, top: y, width: w, height: h, opacity: panelA, transform: `translateX(${-60 * (1 - panelA)}px)`, boxShadow: "0 12px 40px rgba(0,0,0,0.5)"}}>
      <div style={{height: hdrH, background: CNN.red, display: "flex", alignItems: "center", padding: "0 28px"}}>
        <span style={{fontFamily: FONT, fontSize: Math.min(36, fitSize(chart.title, w - 56, 36, 22)), fontWeight: 800, color: CNN.white, whiteSpace: "nowrap", letterSpacing: -0.5}}>{chart.title}</span>
      </div>
      <div style={{position: "relative", height: bodyH, background: CNN.navy, borderBottom: `6px solid ${CNN.white}`, boxSizing: "border-box"}}>{body}</div>
    </div>
  );
};

const Arrow: React.FC<{dir: "up" | "down"; size: number; color: string; p: number}> = ({dir, size, color, p}) => (
  <svg width={size} height={size} viewBox="0 0 100 100" style={{transform: `translateY(${(dir === "up" ? 1 : -1) * 30 * (1 - p)}px)`, opacity: p}}>
    <polygon points={dir === "up" ? "50,6 94,56 66,56 66,94 34,94 34,56 6,56" : "50,94 94,44 66,44 66,6 34,6 34,44 6,44"} fill={color} />
  </svg>
);

/** 데이터 컷: 사진 없이 큰 숫자 + 화살표 + 차트가 9:16 화면을 꽉 채운다. */
const DataPanel: React.FC<{shot: NewsShot; chart: NewsChart | null; x: number; y: number; w: number; h: number; local: number; props: NewsProps}> = ({shot, chart, x, y, w, h, local, props}) => {
  const a = ramp(local, 0, 8);
  const st = shot.stats?.[0];
  const own = !!chart && ["gauge", "curve", "area", "diverge"].includes(chart.kind);
  const showBig = !!st && !!chart && chart.kind !== "donut" && chart.kind !== "stack" && !own;
  const dense = !!shot.cards?.length || !!shot.flow;
  const cardsH = shot.cards?.length ? 170 : 0;
  const flowH = shot.flow ? (chart ? 340 : Math.min(820, h - 76 - 160)) : 0;
  const denseH = cardsH + flowH + (cardsH ? 14 : 0) + (flowH ? 14 : 0);
  const bigH = showBig ? (dense ? 190 : 300) : 0;
  const titleH = 76;
  const theme = {red: CNN.red, white: CNN.white, gray: CNN.gray, navy: CNN.navy, font: FONT};
  const arrowP = ramp(local, 6, 22);
  const bigText = st ? countUp(st.value, ramp(local, 4, 34)) : "";
  if (shot.flow?.tone && !chart) return <ToneBoard flow={shot.flow} src={shot.outroSource || ""} x={x} y={y} w={w} h={h} local={local} />;
  return (
    <div style={{position: "absolute", left: x, top: y, width: w, height: h, opacity: a}}>
      {chart ? (
        <div style={{height: titleH, background: CNN.red, display: "flex", alignItems: "center", padding: "0 32px", justifyContent: "space-between"}}>
          <span style={{fontFamily: FONT, fontSize: Math.min(44, fitSize(chart.title, w - 200, 44, 26)), fontWeight: 800, color: CNN.white, whiteSpace: "nowrap", letterSpacing: -0.5}}>{chart.title}</span>
          {shot.arrow ? <Arrow dir={shot.arrow} size={46} color={CNN.white} p={arrowP} /> : null}
        </div>
      ) : null}
      {showBig && st ? (
        <div style={{height: bigH, display: "flex", alignItems: "center", justifyContent: "center", gap: 28, color: CNN.white, fontFamily: FONT}}>
          {shot.arrow ? <Arrow dir={shot.arrow} size={dense ? 130 : 190} color={CNN.red} p={arrowP} /> : null}
          <div style={{textAlign: "left"}}>
            <div style={{fontSize: fitSize(bigText, w - (shot.arrow ? 300 : 80), dense ? 150 : 220, 100), fontWeight: 800, lineHeight: 1.05, letterSpacing: -4, textShadow: shadow}}>{bigText}</div>
            <div style={{fontSize: dense ? 32 : 40, fontWeight: 700, color: CNN.gray}}>{st.label}{st.delta ? ` · ${st.delta}` : ""}</div>
          </div>
        </div>
      ) : null}
      {chart ? (
        <div style={{position: "relative", height: h - titleH - bigH - denseH, borderBottom: `8px solid ${CNN.white}`, boxSizing: "border-box"}}>
          {VIZ_KINDS.includes(chart.kind) ? <NewsDataViz chart={chart} w={w} h={h - titleH - bigH - denseH - 8} g={ramp(local, 4, 38)} /> : <EchartsSvg kind={chart.kind as any} chart={chart} w={w} h={h - titleH - bigH - denseH - 8} g={ramp(local, 4, 38)} theme={theme} />}
          {!showBig && !own && shot.arrow ? <div style={{position: "absolute", right: 36, top: 24}}><Arrow dir={shot.arrow} size={150} color={CNN.red} p={arrowP} /></div> : null}
        </div>
      ) : (
        <>
          <div style={{height: titleH, background: CNN.red, display: "flex", alignItems: "center", padding: "0 32px", fontSize: 44, fontWeight: 800, color: CNN.white, fontFamily: FONT}}>{shot.flow ? "월요일 체크포인트" : "출처 · 면책"}</div>
          <div style={{height: h - titleH - denseH, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 18, color: CNN.white, fontFamily: FONT, textAlign: "center"}}>
            {shot.checkpoint ? (() => {
              const [l1, l2] = shot.checkpoint.split("|");
              return (
                <div style={{width: w - 128, borderLeft: `14px solid ${CNN.red}`, background: "rgba(10,26,47,0.92)", padding: "34px 40px", textAlign: "left", boxSizing: "border-box", boxShadow: "0 10px 30px rgba(0,0,0,0.5)"}}>
                  <div style={{fontSize: 38, fontWeight: 800, color: CNN.red, background: CNN.white, display: "inline-block", padding: "2px 16px", marginBottom: 18}}>체크포인트</div>
                  <div style={{fontSize: fitSize(l1 || "", w - 128 - 94, 84, 40), fontWeight: 800, letterSpacing: -2, whiteSpace: "nowrap", lineHeight: 1.25}}>{l1}</div>
                  <div style={{fontSize: fitSize(l2 || "", w - 128 - 94, 84, 40), fontWeight: 800, letterSpacing: -2, whiteSpace: "nowrap", lineHeight: 1.25}}>{l2}</div>
                </div>
              );
            })() : null}
            <div style={{marginTop: shot.checkpoint ? 40 : 0, background: shot.checkpoint ? "rgba(255,255,255,0.1)" : "none", borderTop: shot.checkpoint ? `4px solid ${CNN.red}` : "none", padding: shot.checkpoint ? "14px 36px" : 0, fontSize: shot.checkpoint ? fitSize("출처 · " + (shot.outroSource || ""), w - 128, 44, 26) : fitSize(shot.outroSource || "KIEP · 한국은행", w - 80, 80, 30), fontWeight: 800, letterSpacing: shot.checkpoint ? 0 : -2, whiteSpace: "nowrap"}}>{shot.checkpoint ? "출처 · " : ""}{shot.outroSource || "KIEP · 한국은행"}</div>
            <div style={{fontSize: 30, fontWeight: 700, color: CNN.gray}}>{props.source || ""}</div>
          </div>
        </>
      )}
      {shot.cards?.length ? <CardsRow cards={shot.cards} x={20} y={h - denseH} w={w - 40} h={cardsH} local={local} /> : null}
      {shot.flow ? <FlowBox flow={shot.flow} x={20} y={h - flowH} w={w - 40} h={flowH} local={local} /> : null}
    </div>
  );
};

/** 조건 3개 밝은 대비 카드(모바일 가독성): 큰 제목 + 좌측 색 바·배지 + 큰 글씨. */
const ToneBoard: React.FC<{flow: NonNullable<NewsShot["flow"]>; src: string; x: number; y: number; w: number; h: number; local: number}> = ({flow, src, x, y, w, h, local}) => {
  const up = flow.tone === "up";
  const col = up ? "#10B981" : "#EF4444";
  const titleH = 150, srcH = 44, gap = 18;
  const n = flow.steps.length;
  const ch = (h - titleH - srcH - gap * (n + 1)) / n;
  return (
    <div style={{position: "absolute", left: x, top: y, width: w, height: h, fontFamily: FONT, opacity: ramp(local, 0, 8)}}>
      <div style={{height: titleH, background: col, display: "flex", alignItems: "center", padding: "0 40px", gap: 24, color: CNN.white, fontSize: 92, fontWeight: 800, letterSpacing: -3}}>
        <span style={{fontSize: 84}}>{up ? "▲" : "⚠"}</span>{flow.title}
      </div>
      {flow.steps.map((st, i) => {
        const a = ramp(local, 8 + i * 5, 20 + i * 5);
        return (
          <div key={i} style={{position: "absolute", left: 20, top: titleH + gap + i * (ch + gap), width: w - 40, height: ch, background: "#F4F7FB", borderLeft: `26px solid ${col}`, boxSizing: "border-box", display: "flex", alignItems: "center", gap: 26, padding: "0 28px", opacity: a, transform: `translateY(${24 * (1 - a)}px)`, boxShadow: "0 8px 24px rgba(0,0,0,0.5)"}}>
            <div style={{width: 96, height: 96, borderRadius: 48, flex: "none", background: col, color: CNN.white, fontSize: 64, fontWeight: 800, display: "flex", alignItems: "center", justifyContent: "center"}}>{up ? "✓" : "!"}</div>
            <div style={{fontSize: fitSize(st.label, w - 40 - 26 - 56 - 96 - 26, 78, 40), fontWeight: 800, color: "#0A1A2F", letterSpacing: -2, whiteSpace: "nowrap"}}>{st.label}</div>
          </div>
        );
      })}
      <div style={{position: "absolute", left: 0, bottom: 0, width: w, height: srcH, textAlign: "center", fontSize: 26, fontWeight: 600, color: CNN.gray}}>{src}</div>
    </div>
  );
};

/** 보조 비교 수치 카드 2~3개(가로 나열). */
const CardsRow: React.FC<{cards: NonNullable<NewsShot["cards"]>; x: number; y: number; w: number; h: number; local: number}> = ({cards, x, y, w, h, local}) => {
  const gap = 14;
  const n = cards.length;
  const cw = (w - gap * (n - 1)) / n;
  return (
    <div style={{position: "absolute", left: x, top: y, width: w, height: h, display: "flex", gap}}>
      {cards.map((c, i) => {
        const a = ramp(local, 6 + i * 4, 18 + i * 4);
        const hot = i === 0;
        return (
          <div key={i} style={{width: cw, height: h, boxSizing: "border-box", background: hot ? CNN.red : "rgba(16,40,74,0.96)", borderTop: `6px solid ${hot ? CNN.white : CNN.red}`, padding: "10px 16px", opacity: a, transform: `translateY(${20 * (1 - a)}px)`, color: CNN.white, fontFamily: FONT, display: "flex", flexDirection: "column", justifyContent: "center", overflow: "hidden", boxShadow: "0 8px 24px rgba(0,0,0,0.45)"}}>
            <div style={{fontSize: 26, fontWeight: 700, color: hot ? CNN.white : CNN.gray, whiteSpace: "nowrap"}}>{c.label}</div>
            <div style={{fontSize: fitSize(c.value, cw - 32, 58, 30), fontWeight: 800, letterSpacing: -2, lineHeight: 1.1, whiteSpace: "nowrap"}}>{countUp(c.value, ramp(local, 8, 36))}</div>
            {c.note ? <div style={{fontSize: 24, fontWeight: 600, color: hot ? CNN.white : CNN.gray, whiteSpace: "nowrap"}}>{c.note}</div> : null}
          </div>
        );
      })}
    </div>
  );
};

/** 원인→결과 파급 흐름 박스: 세로 단계, 현재 단계 레드 점등·지난 단계 화이트·남은 단계 흐리게. */
const FlowBox: React.FC<{flow: NonNullable<NewsShot["flow"]>; x: number; y: number; w: number; h: number; local: number}> = ({flow, x, y, w, h, local}) => {
  const hdr = 48;
  const steps = flow.steps;
  const rowH = (h - hdr) / steps.length;
  const a = ramp(local, 10, 22);
  return (
    <div style={{position: "absolute", left: x, top: y, width: w, height: h, opacity: a, background: "rgba(10,26,47,0.96)", borderLeft: `10px solid ${CNN.red}`, boxSizing: "border-box", fontFamily: FONT, boxShadow: "0 8px 24px rgba(0,0,0,0.45)"}}>
      <div style={{height: hdr, lineHeight: `${hdr}px`, padding: "0 22px", background: CNN.white, color: CNN.char, fontSize: 28, fontWeight: 800}}>{flow.title || "파급 흐름"}</div>
      {steps.map((st, i) => {
        const on = flow.active === i;
        const done = flow.active < 0 || i < flow.active;
        const fg = on ? CNN.white : done ? CNN.white : "rgba(201,209,220,0.55)";
        return (
          <div key={i} style={{height: rowH, display: "flex", alignItems: "center", gap: 16, padding: "0 20px", background: on ? CNN.red : "transparent", borderTop: i ? "1px solid rgba(255,255,255,0.12)" : "none", color: fg}}>
            <div style={{width: 40, height: 40, borderRadius: 20, flex: "none", background: on ? CNN.white : "transparent", border: `3px solid ${on ? CNN.white : fg}`, color: on ? CNN.red : fg, fontSize: 24, fontWeight: 800, display: "flex", alignItems: "center", justifyContent: "center"}}>{i + 1}</div>
            <div style={{fontSize: fitSize(st.label, w - 300, 30, 20), fontWeight: 800, whiteSpace: "nowrap", flex: 1}}>{st.label}</div>
            {st.value ? <div style={{fontSize: fitSize(st.value, 330, 30, 20), fontWeight: 800, whiteSpace: "nowrap", color: on ? CNN.white : done ? "#FFD9D9" : fg}}>{st.value}</div> : null}
          </div>
        );
      })}
    </div>
  );
};

/** 실사 훅 컷 큰 카운팅 숫자. */
const HeroNumber: React.FC<{shot: NewsShot; y: number; w: number; local: number}> = ({shot, y, w, local}) => {
  const st = shot.stats?.[0];
  if (!st) return null;
  const a = ramp(local, 2, 14);
  if (shot.dual && shot.stats && shot.stats.length >= 2) {
    const two = shot.stats.slice(0, 2);
    return (
      <div style={{position: "absolute", left: 0, top: y - 40, width: w, opacity: a, fontFamily: FONT, color: CNN.white, display: "flex", flexDirection: "column", alignItems: "center", gap: 26, transform: `scale(${0.92 + 0.08 * a})`}}>
        {two.map((t, i) => {
          const up = t.tone !== "down";
          const txt = countUp(t.value, ramp(local, 4 + i * 4, 36));
          return (
            <div key={i} style={{width: w - 80, background: up ? "rgba(16,185,129,0.92)" : "rgba(239,68,68,0.92)", padding: "18px 36px", display: "flex", alignItems: "center", justifyContent: "space-between", boxShadow: "0 10px 30px rgba(0,0,0,0.55)"}}>
              <div style={{fontSize: 84, fontWeight: 800, letterSpacing: -3}}>{t.label.replace("SK", "")}</div>
              <div style={{fontSize: 150, fontWeight: 800, letterSpacing: -6, textShadow: "0 4px 18px rgba(0,0,0,0.5)"}}>{txt}</div>
            </div>
          );
        })}
      </div>
    );
  }
  const t = countUp(st.value, ramp(local, 4, 36));
  return (
    <div style={{position: "absolute", left: 0, top: y, width: w, textAlign: "center", opacity: a, fontFamily: FONT, color: CNN.white, transform: `scale(${0.92 + 0.08 * a})`}}>
      <div style={{fontSize: fitSize(t, w - 120, 330, 160), fontWeight: 800, lineHeight: 1, letterSpacing: -8, textShadow: "0 6px 28px rgba(0,0,0,0.85)"}}>{t}</div>
      <div style={{display: "inline-block", marginTop: 10, background: CNN.red, padding: "6px 30px", fontSize: 46, fontWeight: 800}}>{st.label}{st.delta ? ` · ${st.delta}` : ""}</div>
    </div>
  );
};

export const StoryGenNewsCnn: React.FC<NewsProps> = (props) => {
  const frame = useCurrentFrame();
  const video = useVideoConfig();
  const W = props.format?.width ?? video.width;
  const H = props.format?.height ?? video.height;
  const shots: NewsShot[] = Array.isArray(props.shots) ? props.shots : [];
  const tf = transitionFrames(props);
  const at = shotAt(shots, frame);
  const shot = at.shot;
  // static_numbers: 짧은 컷에서 카운트업 중간값(12/21 → 11/21)이 보이지 않게 등장 애니메이션을 끈다
  const local = props.static_numbers ? 999 : at.local;
  const audioFile = props.audio && !props.audio.muted && props.audio.file ? props.audio.file : null;
  const m = 56;
  const wide = W > H;
  const chart = shot?.chart && (shot.chart.series?.length ?? 0) >= 2 ? shot.chart : null;
  const lowW = props.safeBottom ? 960 - m * 2 + 36 : W - m * 2;
  const headText = (shot?.headline || props.headline || "").trim();
  const head = fitHeadline(headText, [0, 0, lowW - 40, 200], wide ? 48 : 52, 2);
  const tagA = ramp(local, 0, 8);
  const barA = ramp(local, 2, 12);
  const stats = (shot?.stats || []).slice(0, 3);
  const statText = stats.map((s) => `${s.label}  ${countUp(s.value, ramp(local, 4, 30))}`).join("   |   ");
  const tickerItems = (props.ticker || []).filter(Boolean);
  const tickH = 68;
  // safeBottom 옵션: 우측 UI 열(x>960)도 피하도록 로어서드 폭을 884px 로 제한
  const tickY = props.safeBottom ? props.safeBottom - tickH : H - (wide ? 70 : 190);
  const lowY = tickY - 8 - (wide ? 190 : 290);
  const credit = shot?.layout === "data" ? "" : (shot?.source || "").trim();
  const speed = 3;
  const tickText = tickerItems.join("      ●      ");
  const unitW = Math.max(1, textWidth(tickText, 32) * 1.06 + 160);
  const off = (speed * frame) % unitW;

  return (
    <div style={{position: "absolute", inset: 0, width: W, height: H, background: CNN.navy, overflow: "hidden", fontFamily: FONT}}>
      {audioFile ? <Audio src={staticFile(audioFile)} /> : null}
      <Bg shots={shots} frame={frame} props={props} W={W} H={H} tf={tf} />
      {/* 하단만 살짝 어둡게: 실사는 거의 그대로 */}
      <div style={{position: "absolute", inset: 0, background: `linear-gradient(180deg, rgba(0,0,0,0.45) 0%, rgba(0,0,0,0) 16%, rgba(0,0,0,0) 55%, rgba(0,0,0,0.55) 100%)`}} />

      {/* 상단: 속보 태그(레드) + 채널 범퍼 */}
      <div style={{position: "absolute", left: m, top: 96, display: "flex", height: 64, opacity: tagA, transform: `translateX(${-40 * (1 - tagA)}px)`}}>
        <div style={{background: CNN.red, color: CNN.white, padding: "0 26px", display: "flex", alignItems: "center", fontSize: 38, fontWeight: 800, letterSpacing: 1}}>{(props.kicker || "속보").split("·")[0].trim()}</div>
        <div style={{background: CNN.white, color: CNN.char, padding: "0 24px", display: "flex", alignItems: "center", fontSize: 34, fontWeight: 800}}>{(props.kicker || "").split("·")[1]?.trim() || "경제"}</div>
      </div>
      <div style={{position: "absolute", right: m, top: 96, height: 64, display: "flex", alignItems: "center", background: "rgba(10,26,47,0.88)", borderLeft: `8px solid ${CNN.red}`, padding: "0 22px", color: CNN.white, fontSize: 30, fontWeight: 800}}>{props.brand || ""}</div>

      {shot?.layout === "data" ? (
        <DataPanel shot={shot} chart={chart} x={0} y={wide ? 180 : 190} w={W} h={lowY - (wide ? 180 : 190) - 24} local={local} props={props} />
      ) : shot?.bigNumber ? (
        <>
          <HeroNumber shot={shot} y={wide ? 200 : 330} w={W} local={local} />
          {shot.cards?.length ? <CardsRow cards={shot.cards} x={m} y={800} w={W - m * 2} h={170} local={local} /> : null}
          {shot.flow ? <FlowBox flow={shot.flow} x={m} y={990} w={W - m * 2} h={340} local={local} /> : null}
        </>
      ) : chart ? (
        shot?.cards?.length || shot?.flow ? (
          <>
            <BroadcastChart chart={chart} x={m} y={190} w={W - m * 2} h={590} local={local} />
            {shot.cards?.length ? <CardsRow cards={shot.cards} x={m} y={800} w={W - m * 2} h={170} local={local} /> : null}
            {shot.flow ? <FlowBox flow={shot.flow} x={m} y={990} w={W - m * 2} h={340} local={local} /> : null}
          </>
        ) : (
          <BroadcastChart chart={chart} x={m} y={lowY - (wide ? 330 : chart.kind === "area" ? 800 : 560)} w={W - m * 2} h={wide ? 320 : chart.kind === "area" ? 780 : 520} local={local} />
        )
      ) : null}

      {/* 로어 서드: 레드 라벨 → 화이트 헤드라인 바 → 네이비 서브 바 */}
      <div style={{position: "absolute", left: m, bottom: H - (tickY - 40), width: lowW, opacity: barA, transform: `translateY(${30 * (1 - barA)}px)`}}>
        {shot?.chiron ? (
          <div style={{display: "inline-block", background: CNN.red, color: CNN.white, padding: "0 24px", height: 58, lineHeight: "58px", fontSize: 32, fontWeight: 800, whiteSpace: "nowrap"}}>{shot.chiron}</div>
        ) : null}
        <div style={{background: CNN.white, borderLeft: `14px solid ${CNN.red}`, padding: "14px 26px", boxShadow: "0 10px 30px rgba(0,0,0,0.45)"}}>
          {head.lines.map((l, i) => (
            <div key={i} style={{fontSize: head.size, lineHeight: `${head.lineH}px`, fontWeight: 800, color: CNN.char, letterSpacing: -1.5, whiteSpace: "nowrap", overflow: "hidden"}}>{l}</div>
          ))}
        </div>
        <div style={{background: CNN.navy2, color: CNN.white, padding: "0 26px", height: 72, lineHeight: "72px", fontSize: Math.min(36, fitSize(statText || props.source || "", lowW - 52, 36, 22)), fontWeight: 700, whiteSpace: "nowrap", overflow: "hidden"}}>
          {statText || props.source || ""}
        </div>
      </div>

      {shot?.pip ? (
        <div style={{position: "absolute", right: m, top: shot.pip.top ?? 176, width: shot.pip.w ?? 360, opacity: tagA, boxShadow: "0 8px 24px rgba(0,0,0,0.6)", border: `4px solid ${CNN.white}`, background: "#000"}}>
          {(props.assets?.[shot.pip.asset] ?? shot.pip.asset).endsWith(".mp4")
            ? <OffthreadVideo src={staticFile(props.assets?.[shot.pip.asset] ?? shot.pip.asset)} muted style={{display: "block", width: "100%", aspectRatio: "16 / 9", objectFit: "cover"}} />
            : <Img src={staticFile(props.assets?.[shot.pip.asset] ?? shot.pip.asset)} style={{display: "block", width: "100%", aspectRatio: "16 / 9", objectFit: "cover"}} />}
          <div style={{position: "absolute", left: 0, bottom: 0, background: CNN.red, color: CNN.white, padding: "2px 12px", fontSize: 22, fontWeight: 800}}>{shot.pip.source}</div>
        </div>
      ) : null}

      {credit ? <div style={{position: "absolute", left: m, top: tickY - 34, fontSize: 20, color: CNN.white, textShadow: shadow, whiteSpace: "nowrap"}}>사진 · {credit}</div> : null}

      {/* 티커: 레드 라벨 + 화이트 바 위 네이비 글자 */}
      <div style={{position: "absolute", left: 0, top: tickY, width: W, height: tickH, background: CNN.white, overflow: "hidden", borderTop: `4px solid ${CNN.red}`, boxSizing: "border-box"}}>
        {[0, 1, 2].map((c) => (
          <div key={c} style={{position: "absolute", left: c * unitW - off + 220, top: 0, height: "100%", display: "flex", alignItems: "center", fontSize: 32, fontWeight: 800, color: CNN.navy, whiteSpace: "nowrap"}}>{tickText}</div>
        ))}
        <div style={{position: "absolute", left: 0, top: 0, height: "100%", width: 200, background: CNN.red, color: CNN.white, display: "flex", alignItems: "center", justifyContent: "center", fontSize: (props.tickerLabel || "속보").length > 3 ? 27 : 34, fontWeight: 800}}>{props.tickerLabel || "속보"}</div>
      </div>
    </div>
  );
};
