import React from "react";
import {Audio, Img, OffthreadVideo, Sequence, staticFile, useCurrentFrame, useVideoConfig} from "remotion";
import {FONT} from "../util";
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

const Bg: React.FC<{shots: NewsShot[]; frame: number; props: NewsProps; W: number; H: number; tf: number}> = ({shots, frame, props, W, H, tf}) => (
  <>
    {shots.map((s, i) => {
      const [f0, f1] = s.frames;
      const op = i === 0 ? 1 : clamp01((frame - (f0 - tf)) / tf);
      if (op <= 0) return null;
      const rel = s.background?.asset ? props.assets?.[s.background.asset] ?? s.background.asset : null;
      if (s.background?.kind === "video" && rel) {
        return (
          <Sequence key={`${s.id}-v`} from={f0} durationInFrames={Math.max(1, f1 - f0)} layout="none">
            <OffthreadVideo src={staticFile(rel)} muted style={{position: "absolute", left: 0, top: 0, width: W, height: H, objectFit: "cover"}} />
          </Sequence>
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
  const body =
    chart.kind === "line" ? (() => {
      const iw = w - pad * 2 - 260;
      const ih = bodyH - pad * 2 - 40;
      const min = Math.min(...series.map((s) => s.value));
      const span = Math.max(0.0001, max - min);
      const pts = series.map((s, i) => [pad + (iw * i) / Math.max(1, series.length - 1), pad + ih - ((s.value - min) / span) * ih] as const);
      const d = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(" ");
      const g = ramp(local, 6, 36);
      const last = pts[pts.length - 1];
      const lastV = series[series.length - 1].value;
      return (
        <svg width={w} height={bodyH} style={{position: "absolute", left: 0, top: 0}}>
          <line x1={pad} x2={pad + iw} y1={pad + ih} y2={pad + ih} stroke={CNN.gray} strokeOpacity={0.35} strokeWidth={2} />
          <path d={d} fill="none" stroke={CNN.white} strokeWidth={10} strokeLinecap="round" strokeLinejoin="round" pathLength={1} strokeDasharray={1} strokeDashoffset={1 - g} />
          {g > 0.98 ? <circle cx={last[0]} cy={last[1]} r={16} fill={CNN.red} stroke={CNN.white} strokeWidth={5} /> : null}
          {pts.map((p, i) => (
            <text key={i} x={p[0]} y={pad + ih + 40} fill={CNN.gray} fontFamily={FONT} fontSize={28} fontWeight={700} textAnchor={i === 0 ? "start" : "end"}>
              {series[i].label}
            </text>
          ))}
          <text x={pad + iw + 22} y={last[1] + 14} fill={CNN.white} fontFamily={FONT} fontSize={52} fontWeight={800}>
            {(lastV >= 0 && unit === "%p" ? "+" : "") + countUp(String(lastV), g)}{unit}
          </text>
        </svg>
      );
    })() : (
      <>
        {series.slice(0, 4).map((s, i) => {
          const rowH = Math.min(130, (bodyH - pad * 2) / Math.min(4, series.length));
          const labW = 210;
          const barMax = w - pad * 2 - labW - 190;
          const g = ramp(local, 4 + i * 4, 30 + i * 4);
          const lead = s.value === max;
          return (
            <div key={i} style={{position: "absolute", left: pad, top: pad + i * rowH, height: rowH - 14, width: w - pad * 2, display: "flex", alignItems: "center"}}>
              <div style={{flex: "0 0 auto", width: labW, fontFamily: FONT, fontSize: Math.min(34, fitSize(s.label, labW - 12, 34, 20)), fontWeight: 700, color: CNN.white, whiteSpace: "nowrap"}}>{s.label}</div>
              <div style={{flex: "0 0 auto", width: barMax, height: rowH - 34, background: "rgba(255,255,255,0.1)"}}>
                <div style={{width: Math.max(6, (barMax * s.value) / max) * g, height: "100%", background: lead ? CNN.red : CNN.white}} />
              </div>
              <div style={{marginLeft: 20, fontFamily: FONT, fontSize: 46, fontWeight: 800, color: CNN.white, whiteSpace: "nowrap"}}>
                {countUp(String(s.value), g)}{unit}
              </div>
            </div>
          );
        })}
      </>
    );
  return (
    <div style={{position: "absolute", left: x, top: y, width: w, height: h, opacity: panelA, transform: `translateX(${-60 * (1 - panelA)}px)`, boxShadow: "0 12px 40px rgba(0,0,0,0.5)"}}>
      <div style={{height: hdrH, background: CNN.red, display: "flex", alignItems: "center", padding: "0 28px"}}>
        <span style={{fontFamily: FONT, fontSize: Math.min(36, fitSize(chart.title, w - 56, 36, 22)), fontWeight: 800, color: CNN.white, whiteSpace: "nowrap", letterSpacing: -0.5}}>{chart.title}</span>
      </div>
      <div style={{position: "relative", height: bodyH, background: CNN.navy, borderBottom: `6px solid ${CNN.white}`, boxSizing: "border-box"}}>{body}</div>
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
  const {shot, local} = shotAt(shots, frame);
  const audioFile = props.audio && !props.audio.muted && props.audio.file ? props.audio.file : null;
  const m = 56;
  const wide = W > H;
  const chart = shot?.chart && (shot.chart.series?.length ?? 0) >= 2 ? shot.chart : null;
  const headText = (shot?.headline || props.headline || "").trim();
  const head = fitHeadline(headText, [0, 0, W - m * 2 - 40, 200], wide ? 48 : 52, 2);
  const tagA = ramp(local, 0, 8);
  const barA = ramp(local, 2, 12);
  const stats = (shot?.stats || []).slice(0, 3);
  const statText = stats.map((s) => `${s.label}  ${countUp(s.value, ramp(local, 4, 30))}`).join("   |   ");
  const tickerItems = (props.ticker || []).filter(Boolean);
  const tickY = H - (wide ? 70 : 190);
  const tickH = 68;
  const lowY = tickY - 8 - (wide ? 190 : 290);
  const credit = (shot?.source || "").trim();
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

      {chart ? <BroadcastChart chart={chart} x={m} y={lowY - (wide ? 330 : 560)} w={W - m * 2} h={wide ? 320 : 520} local={local} /> : null}

      {/* 로어 서드: 레드 라벨 → 화이트 헤드라인 바 → 네이비 서브 바 */}
      <div style={{position: "absolute", left: m, bottom: H - (tickY - 40), width: W - m * 2, opacity: barA, transform: `translateY(${30 * (1 - barA)}px)`}}>
        {shot?.chiron ? (
          <div style={{display: "inline-block", background: CNN.red, color: CNN.white, padding: "0 24px", height: 58, lineHeight: "58px", fontSize: 32, fontWeight: 800, whiteSpace: "nowrap"}}>{shot.chiron}</div>
        ) : null}
        <div style={{background: CNN.white, borderLeft: `14px solid ${CNN.red}`, padding: "14px 26px", boxShadow: "0 10px 30px rgba(0,0,0,0.45)"}}>
          {head.lines.map((l, i) => (
            <div key={i} style={{fontSize: head.size, lineHeight: `${head.lineH}px`, fontWeight: 800, color: CNN.char, letterSpacing: -1.5, whiteSpace: "nowrap", overflow: "hidden"}}>{l}</div>
          ))}
        </div>
        <div style={{background: CNN.navy2, color: CNN.white, padding: "0 26px", height: 72, lineHeight: "72px", fontSize: Math.min(36, fitSize(statText || props.source || "", W - m * 2 - 52, 36, 22)), fontWeight: 700, whiteSpace: "nowrap", overflow: "hidden"}}>
          {statText || props.source || ""}
        </div>
      </div>

      {credit ? <div style={{position: "absolute", left: m, top: tickY - 34, fontSize: 20, color: CNN.white, textShadow: shadow, whiteSpace: "nowrap"}}>사진 · {credit}</div> : null}

      {/* 티커: 레드 라벨 + 화이트 바 위 네이비 글자 */}
      <div style={{position: "absolute", left: 0, top: tickY, width: W, height: tickH, background: CNN.white, overflow: "hidden", borderTop: `4px solid ${CNN.red}`, boxSizing: "border-box"}}>
        {[0, 1, 2].map((c) => (
          <div key={c} style={{position: "absolute", left: c * unitW - off + 220, top: 0, height: "100%", display: "flex", alignItems: "center", fontSize: 32, fontWeight: 800, color: CNN.navy, whiteSpace: "nowrap"}}>{tickText}</div>
        ))}
        <div style={{position: "absolute", left: 0, top: 0, height: "100%", width: 200, background: CNN.red, color: CNN.white, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 34, fontWeight: 800}}>속보</div>
      </div>
    </div>
  );
};
