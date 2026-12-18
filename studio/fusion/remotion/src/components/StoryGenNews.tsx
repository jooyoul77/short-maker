import React from "react";
import {Img, staticFile, useCurrentFrame, useVideoConfig} from "remotion";
import {FONT} from "../util";
import {
  FALLBACK_PALETTE,
  NewsPalette,
  NewsProps,
  NewsShot,
  NewsTypeScale,
  Rect,
  clamp01,
  fitHeadline,
  fitSize,
  lighten,
  ramp,
  rectStyle,
  rgba,
  safeMargins,
  shotAt,
  pruneLine,
  textWidth,
  toneColor,
  transitionFrames,
} from "../storygenNews";
import {StoryGenNewsChart} from "./StoryGenNewsChart";

/**
 * StoryGen 뉴스판(세로 9:16 / 가로 16:9) — `storygen_news_props_v1`만 읽는 순수 컴포넌트.
 *
 * 지키는 것
 * - `layout`의 좌표는 StoryGen이 확정해 넘긴 값이다. 여기서 다시 계산하거나 옮기지 않는다.
 * - 축 눈금·축 숫자를 그리지 않는다(뉴스판 규칙). 값 라벨·항목 이름·출처만 남긴다.
 * - 컷 배경/내용은 `frames`로만 전환한다(드리프트 없음). 배경만 크로스페이드, 글자는 컷 시작에 맞춰 올라온다.
 * - `photo: "real"`은 사진을 주인공으로(전면 + 스크림 + 하단 라벨), `"graphic"`은 그림을 흐린 질감으로 깔고 패널 위주로.
 */
export const StoryGenNews: React.FC<NewsProps> = (props) => {
  const frame = useCurrentFrame();
  const video = useVideoConfig();
  const palette: NewsPalette = {...FALLBACK_PALETTE, ...(props.palette || {})};
  const ts: NewsTypeScale = props.type_scale || {
    headline: 96, kicker: 40, stat_label: 28, stat_value: 56, chart_title: 34, chiron: 36, ticker: 30, source: 24,
  };
  const W = props.format?.width ?? video.width;
  const H = props.format?.height ?? video.height;
  const total = Math.max(1, props.format?.frames ?? video.durationInFrames);
  const shots: NewsShot[] = Array.isArray(props.shots) ? props.shots : [];
  const layout = props.layout;
  const tf = transitionFrames(props);
  const margins = safeMargins(props);
  const {shot, local} = shotAt(shots, frame);
  const progress = clamp01(frame / Math.max(1, total - 1));

  const headlineText = (shot?.headline || props.headline || "").trim();
  const head = fitHeadline(headlineText, layout.headline, ts.headline, 3);
  const kicker = (props.kicker || "").trim();
  const brand = (props.brand || "").trim();
  const real = (shot?.photo ?? "real") === "real";
  const chartSource = shot?.chart?.source || props.source || "";
  const hasChart = Boolean(shot?.chart && (shot.chart.series?.length ?? 0) >= 2);
  const stats = shot?.stats || [];
  // 계약 좌표가 치론과 겹치는 경우(가로 레이아웃) 카드가 치론을 덮지 않게 높이만 줄인다(좌표는 그대로).
  const statsGapToChiron = layout.chiron[1] - layout.stats[1];
  const statsH = Math.max(0, Math.min(layout.stats[3], statsGapToChiron > 0 ? statsGapToChiron - 10 : layout.stats[3]));
  const statsRect: Rect = [layout.stats[0], layout.stats[1], layout.stats[2], statsH];
  const statsCompact = statsH < 120;
  const showShotTag = statsGapToChiron < 0 || layout.chiron[1] - (layout.stats[1] + statsH) >= 46;
  // 배너와 같은 말을 패널에 또 쓰지 않는다(중복 문장만 덜어 낸다).
  const panelText = pruneLine(shot?.line || "", headlineText);
  const showKeyLine = Boolean(!hasChart && panelText);
  const showSignOff = !hasChart && !showKeyLine && stats.length === 0;

  const kickerA = ramp(local, 0, 8);
  const headA = ramp(local, 0, 8);
  const chartA = ramp(local, 0, 8);
  const sourceA = ramp(local, 0, 10);
  const chironA = 1;

  return (
    <div style={{position: "absolute", inset: 0, width: W, height: H, background: palette.bg, overflow: "hidden", fontFamily: FONT}}>
      <Backgrounds shots={shots} frame={frame} props={props} palette={palette} W={W} H={H} tf={tf} />
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: real
            ? `linear-gradient(180deg, ${rgba(palette.bg, 0.8)} 0%, ${rgba(palette.bg, 0.46)} ${H * 0.18}px, ${rgba(palette.bg, 0.5)} ${H * 0.33}px, ${rgba(palette.bg, 0.78)} ${H * 0.47}px, ${rgba(palette.bg, 0.93)} ${H * 0.58}px, ${palette.bg} ${H * 0.67}px, ${palette.bg} 100%)`
            : `linear-gradient(180deg, ${rgba(palette.bg, 0.86)} 0%, ${rgba(palette.bg, 0.72)} ${H * 0.24}px, ${rgba(palette.bg, 0.9)} ${H * 0.44}px, ${palette.bg} ${H * 0.6}px, ${palette.bg} 100%)`,
        }}
      />
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: `radial-gradient(72% 38% at 20% 4%, ${rgba("#386ebe", 0.2)} 0%, rgba(0,0,0,0) 70%)`,
        }}
      />

      {/* 상단 진행 바 — 짧은 영상에서 위치 감각만 준다 */}
      <div style={{position: "absolute", left: 0, top: 0, width: W, height: 8, background: rgba("#ffffff", 0.08)}} />
      <div
        style={{
          position: "absolute",
          left: 0,
          top: 0,
          width: Math.max(4, W * progress),
          height: 8,
          background: `linear-gradient(90deg, ${palette.accent}, #ff8a3d)`,
          boxShadow: `0 0 18px ${rgba(palette.accent, 0.55)}`,
        }}
      />

      {/* 킥커 + 브랜드 */}
      {kicker ? (
        <div
          style={{
            ...rectStyle(layout.kicker),
            display: "flex",
            alignItems: "center",
            gap: 16,
            opacity: 0.86 + 0.14 * kickerA,
            transform: `translateX(${-12 * (1 - kickerA)}px)`,
          }}
        >
          <div
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 14,
              height: layout.kicker[3],
              maxWidth: layout.kicker[2],
              padding: "0 24px",
              borderRadius: 999,
              background: rgba(palette.panel, 0.8),
              border: `2px solid ${rgba(palette.accent, 0.55)}`,
              boxSizing: "border-box",
              whiteSpace: "nowrap",
            }}
          >
            <span style={{width: 14, height: 14, borderRadius: 2, background: palette.alert, display: "inline-block"}} />
            <span
              style={{
                fontFamily: FONT,
                fontSize: Math.min(ts.kicker, fitSize(kicker, layout.kicker[2] - 90, ts.kicker, 24)),
                fontWeight: 700,
                lineHeight: `${layout.kicker[3] - 4}px`,
                color: palette.ink,
                letterSpacing: -0.5,
              }}
            >
              {kicker}
            </span>
          </div>
        </div>
      ) : null}
      {brand ? (
        <div
          style={{
            position: "absolute",
            right: margins.right,
            top: layout.kicker[1] + 4,
            height: layout.kicker[3] - 8,
            display: "flex",
            alignItems: "center",
            padding: "0 18px",
            borderRadius: 999,
            background: rgba("#080c18", 0.6),
            border: `2px solid ${rgba(palette.ink, 0.14)}`,
            boxSizing: "border-box",
            opacity: 0.86 + 0.14 * kickerA,
            whiteSpace: "nowrap",
          }}
        >
          <span style={{fontFamily: FONT, fontSize: 28, fontWeight: 700, color: rgba(palette.ink, 0.86), letterSpacing: -0.6}}>
            {brand}
          </span>
        </div>
      ) : null}

      {/* 헤드라인 배너 */}
      {headlineText ? (
        <div style={{...rectStyle(layout.headline), opacity: 0.9 + 0.1 * headA, transform: `translateY(${16 * (1 - headA)}px)`}}>
          {head.lines.map((line, i) => (
            <div
              key={i}
              style={{
                fontFamily: FONT,
                fontSize: head.size,
                lineHeight: `${head.lineH}px`,
                fontWeight: 700,
                color: palette.ink,
                letterSpacing: -2,
                whiteSpace: "nowrap",
                textShadow: "0 6px 24px rgba(0,0,0,0.6), 0 2px 0 rgba(0,0,0,0.35)",
              }}
            >
              {richText(line, palette)}
            </div>
          ))}
        </div>
      ) : null}

      {/* 차트 카드 */}
      {hasChart && shot?.chart ? (
        <div style={{...rectStyle(layout.chart), opacity: 0.88 + 0.12 * chartA, transform: `translateY(${12 * (1 - chartA)}px)`}}>
          <StoryGenNewsChart
            rect={[0, 0, layout.chart[2], layout.chart[3]]}
            chart={shot.chart}
            palette={palette}
            typeScale={ts}
            local={local}
          />
        </div>
      ) : null}

      {/* 차트가 없는 컷: 같은 자리에 핵심 문장 패널(나레이션 line만 쓴다) */}
      {showKeyLine && shot?.line ? (
        <div style={{...rectStyle(layout.chart), opacity: 0.88 + 0.12 * chartA, transform: `translateY(${12 * (1 - chartA)}px)`}}>
          <KeyLine rect={[0, 0, layout.chart[2], layout.chart[3]]} text={panelText} palette={palette} local={local} />
        </div>
      ) : null}

      {/* 남은 것이 브랜드·출처뿐인 컷(마무리): 빈 사각형 대신 서명 카드 */}
      {showSignOff ? (
        <div style={{...rectStyle(layout.chart), opacity: 0.88 + 0.12 * chartA, transform: `translateY(${12 * (1 - chartA)}px)`}}>
          <SignOff rect={[0, 0, layout.chart[2], layout.chart[3]]} brand={brand} source={props.source || ""} palette={palette} />
        </div>
      ) : null}

      {/* 출처 줄 */}
      <div
        style={{
          ...rectStyle(layout.source),
          display: "flex",
          alignItems: "flex-start",
          gap: 12,
          opacity: 0.86 + 0.14 * sourceA,
          overflow: "hidden",
          whiteSpace: "nowrap",
        }}
      >
        <span style={{width: 5, height: 20, background: palette.alert, display: "inline-block", flex: "0 0 auto"}} />
        <span
          style={{
            fontFamily: FONT,
            fontSize: Math.min(ts.source, fitSize(chartSource, layout.source[2] - 30, ts.source, 16)),
            lineHeight: `${ts.source}px`,
            fontWeight: 400,
            color: rgba(palette.sub, 0.95),
            letterSpacing: -0.2,
          }}
        >
          {chartSource}
        </span>
      </div>

      {/* 숫자 카드 */}
      <StatCards
        rect={statsRect}
        gap={layout.statGap}
        stats={stats}
        palette={palette}
        typeScale={ts}
        local={local}
        compact={statsCompact}
      />

      {/* 컷 종류 라벨(생성/실사 구분) */}
      {shot && showShotTag ? (
        <div
          style={{
            position: "absolute",
            right: margins.right,
            top: layout.chiron[1] - 48,
            display: "flex",
            alignItems: "center",
            gap: 8,
            opacity: 0.86 + 0.14 * sourceA,
            fontFamily: FONT,
            fontSize: 22,
            fontWeight: 400,
            color: rgba(palette.sub, 0.82),
            whiteSpace: "nowrap",
          }}
        >
          <span style={{width: 10, height: 10, display: "inline-block", background: real ? palette.accent : palette.sub}} />
          {real ? "이미지 · 실사 컷" : "이미지 · 그래픽 컷"}
        </div>
      ) : null}

      {/* 치론(하단 로어서드) */}
      <div style={{...rectStyle(layout.chiron), opacity: chironA}}>
        <div
          style={{
            position: "absolute",
            left: 0,
            top: 0,
            width: "100%",
            height: "100%",
            background: `linear-gradient(90deg, ${rgba(palette.accent, 0.16)} 0%, ${rgba(palette.bg, 0.92)} 46%, ${rgba(palette.bg, 0.88)} 100%)`,
            borderTop: `2px solid ${rgba(palette.accent, 0.55)}`,
            boxSizing: "border-box",
          }}
        />
        <div
          style={{
            position: "absolute",
            left: margins.left,
            top: "50%",
            width: 8,
            height: Math.round(layout.chiron[3] * 0.62),
            transform: "translateY(-50%)",
            borderRadius: 4,
            background: palette.accent,
          }}
        />
        {shot?.chiron ? (
          <div
            style={{
              position: "absolute",
              left: margins.left + 26,
              top: "50%",
              transform: "translateY(-50%)",
              height: Math.round(layout.chiron[3] * 0.62),
              display: "flex",
              alignItems: "center",
              padding: "0 20px",
              borderRadius: 10,
              background: palette.accent,
              boxSizing: "border-box",
              whiteSpace: "nowrap",
            }}
          >
            <span
              style={{
                fontFamily: FONT,
                fontSize: Math.min(ts.chiron, fitSize(shot.chiron, layout.chiron[2] * 0.52, ts.chiron, 24)),
                fontWeight: 700,
                color: "#131722",
                letterSpacing: -0.8,
              }}
            >
              {shot.chiron}
            </span>
          </div>
        ) : null}
        <div
          style={{
            position: "absolute",
            left: margins.left + 26 + (shot?.chiron ? Math.min(textWidth(shot.chiron, ts.chiron) + 66, layout.chiron[2] * 0.54) : 0),
            right: margins.right,
            top: "50%",
            transform: "translateY(-50%)",
            fontFamily: FONT,
            fontSize: Math.min(34, fitSize(brand || props.source || "", layout.chiron[2] * 0.4, 34, 20)),
            fontWeight: 700,
            color: rgba(palette.ink, 0.92),
            letterSpacing: -0.6,
            whiteSpace: "nowrap",
            overflow: "hidden",
          }}
        >
          {brand || props.source || ""}
        </div>
      </div>

      {/* 티커 */}
      <Ticker rect={layout.ticker} items={props.ticker || []} frame={frame} palette={palette} size={ts.ticker} />
    </div>
  );
};

/** 배경: 컷 순서대로 겹쳐 그리고, 새 컷만 위에서 페이드 인(아래 컷은 불투명하게 남아 화면이 꺼지지 않는다). */
const Backgrounds: React.FC<{
  shots: NewsShot[];
  frame: number;
  props: NewsProps;
  palette: NewsPalette;
  W: number;
  H: number;
  tf: number;
}> = ({shots, frame, props, palette, W, H, tf}) => (
  <>
    <div
      style={{
        position: "absolute",
        inset: 0,
        background: `radial-gradient(120% 80% at 50% 12%, #16233f 0%, #0a1020 55%, ${palette.bg} 100%)`,
      }}
    />
    {shots.map((s, i) => {
      const [f0, f1] = s.frames;
      const op = i === 0 ? 1 : clamp01((frame - (f0 - tf)) / tf);
      if (op <= 0) return null;
      const [kb0, kb1] = s.background?.kenburns || [1, 1.06];
      const dur = Math.max(1, f1 - f0);
      const t = clamp01((frame - f0) / dur);
      const scale = kb0 + (kb1 - kb0) * t;
      const pan = (kb1 - kb0) * H * 0.35 * t;
      const rel = s.background?.asset ? props.assets?.[s.background.asset] ?? s.background.asset : null;
      const graphic = s.photo === "graphic";
      return (
        <div key={`${s.id}-${i}`} style={{position: "absolute", inset: 0, opacity: op, overflow: "hidden"}}>
          {rel ? (
            <Img
              src={staticFile(rel)}
              style={{
                width: W,
                height: H,
                objectFit: "cover",
                objectPosition: graphic ? "center center" : "center 32%",
                transform: `scale(${scale}) translateY(${-pan}px)`,
                filter: graphic ? "saturate(0.72) blur(3px)" : "saturate(1.02)",
                opacity: graphic ? 0.45 : 1,
              }}
            />
          ) : (
            <div
              style={{
                width: W,
                height: H,
                background: `repeating-linear-gradient(135deg, ${rgba("#16233f", 0.7)} 0px, ${rgba("#16233f", 0.7)} 2px, ${rgba("#0a1020", 0.7)} 2px, ${rgba("#0a1020", 0.7)} 26px)`,
              }}
            />
          )}
        </div>
      );
    })}
  </>
);

/** 차트가 없는 컷의 핵심 문장 패널 — `shots[i].line`만 사용한다(문장 새로 쓰지 않음). */
const KeyLine: React.FC<{rect: Rect; text: string; palette: NewsPalette; local: number}> = ({rect, text, palette, local}) => {
  const padX = 40;
  const box: Rect = [padX, 96, rect[2] - padX * 2, rect[3] - 150];
  const fit = fitHeadline(text, box, 46, 6, 30);
  const a = ramp(local, 0, 10);
  const blockH = fit.lines.length * fit.lineH;
  const top = box[1] + Math.max(0, (box[3] - blockH) / 2);
  return (
    <div
      style={{
        ...rectStyle(rect),
        background: `linear-gradient(165deg, ${rgba(palette.panel, 0.94)}, ${rgba(palette.bg, 0.9)})`,
        border: `2px solid ${rgba("#24365a", 0.95)}`,
        borderRadius: 28,
        boxShadow: "0 22px 60px rgba(0,0,0,0.45)",
        overflow: "hidden",
        boxSizing: "border-box",
      }}
    >
      <div style={{position: "absolute", left: 0, top: 0, width: 6, height: "100%", background: rgba(palette.accent, 0.85)}} />
      <div style={{position: "absolute", left: padX, top: 30, display: "flex", alignItems: "center", gap: 12}}>
        <span style={{width: 12, height: 12, background: palette.accent, display: "inline-block"}} />
        <span style={{fontFamily: FONT, fontSize: 24, fontWeight: 700, color: rgba(palette.accent, 0.92), letterSpacing: 4}}>
          포인트
        </span>
        <span style={{width: 120, height: 2, background: rgba(palette.sub, 0.35), display: "inline-block"}} />
      </div>
      <div style={{position: "absolute", left: padX, top, width: box[2], opacity: a, transform: `translateY(${16 * (1 - a)}px)`}}>
        {fit.lines.map((line, i) => (
          <div
            key={i}
            style={{
              fontFamily: FONT,
              fontSize: fit.size,
              lineHeight: `${fit.lineH}px`,
              fontWeight: 700,
              color: rgba(palette.ink, 0.96),
              letterSpacing: -1.2,
              whiteSpace: "nowrap",
            }}
          >
            {richText(line, palette)}
          </div>
        ))}
      </div>
    </div>
  );
};
/** 남은 것이 브랜드·출처뿐인 컷의 서명 카드(마무리 컷이 빈 사각형으로 남지 않게). */
const SignOff: React.FC<{rect: Rect; brand: string; source: string; palette: NewsPalette}> = ({rect, brand, source, palette}) => (
  <div
    style={{
      ...rectStyle(rect),
      display: "flex",
      flexDirection: "column",
      alignItems: "center",
      justifyContent: "center",
      gap: 22,
      background: `linear-gradient(165deg, ${rgba(palette.panel, 0.9)}, ${rgba(palette.bg, 0.86)})`,
      border: `2px solid ${rgba("#24365a", 0.95)}`,
      borderRadius: 28,
      boxShadow: "0 22px 60px rgba(0,0,0,0.45)",
      overflow: "hidden",
      boxSizing: "border-box",
    }}
  >
    <div style={{width: 96, height: 4, borderRadius: 2, background: palette.accent}} />
    <div style={{fontFamily: FONT, fontSize: 54, fontWeight: 700, color: palette.ink, letterSpacing: -1.4, whiteSpace: "nowrap"}}>
      {brand}
    </div>
    <div style={{fontFamily: FONT, fontSize: 26, fontWeight: 400, color: rgba(palette.sub, 0.9), whiteSpace: "nowrap"}}>
      {source}
    </div>
  </div>
);

/** 숫자 카드: `layout.stats` 안에 `statGap` 간격으로 균등 배치(최대 4개). */
const StatCards: React.FC<{
  rect: Rect;
  gap: number;
  stats: {label: string; value: string; delta?: string; tone?: "up" | "down" | "flat"}[];
  palette: NewsPalette;
  typeScale: NewsTypeScale;
  local: number;
  compact?: boolean;
}> = ({rect, gap, stats, palette, typeScale, local, compact}) => {
  const items = (stats || []).slice(0, 4);
  if (!items.length || rect[3] < 40) return null;
  const n = items.length;
  const cardW = (rect[2] - gap * (n - 1)) / n;
  return (
    <div style={{...rectStyle(rect), display: "flex", gap, alignItems: "stretch"}}>
      {items.map((s, i) => {
        const a = ramp(local, i * 2, 10 + i * 2);
        const tone = toneColor(s.tone, palette);
        const innerW = cardW - 44;
        if (compact) {
          return (
            <div
              key={`${s.label}-${i}`}
              style={{
                flex: 1,
                minWidth: 0,
                position: "relative",
                borderRadius: 14,
                padding: "0 14px",
                boxSizing: "border-box",
                background: `linear-gradient(160deg, ${rgba("#111d34", 0.96)}, ${rgba("#0c1526", 0.94)})`,
                border: `2px solid ${rgba("#24365a", 0.95)}`,
                overflow: "hidden",
                display: "flex",
                alignItems: "center",
                gap: 10,
                opacity: a,
              }}
            >
              <div style={{position: "absolute", left: 0, top: 0, width: 4, height: "100%", background: rgba(tone, 0.75)}} />
              <div
                style={{
                  fontFamily: FONT,
                  fontSize: 22,
                  fontWeight: 700,
                  color: rgba(palette.sub, 0.95),
                  whiteSpace: "nowrap",
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                  flex: "1 1 auto",
                }}
              >
                {s.label}
              </div>
              <div
                style={{
                  fontFamily: FONT,
                  fontSize: Math.min(32, fitSize(s.value || "", innerW * 0.62, 32, 18)),
                  fontWeight: 700,
                  color: palette.ink,
                  whiteSpace: "nowrap",
                  flex: "0 0 auto",
                }}
              >
                {s.value}
              </div>
            </div>
          );
        }
        const valueSize = Math.min(typeScale.stat_value, fitSize(s.value || "", innerW, typeScale.stat_value, 24));
        const labelSize = Math.min(typeScale.stat_label, fitSize(s.label || "", innerW - (s.delta ? 96 : 0), typeScale.stat_label, 18));
        return (
          <div
            key={`${s.label}-${i}`}
            style={{
              flex: 1,
              minWidth: 0,
              position: "relative",
              borderRadius: 22,
              padding: "18px 20px",
              boxSizing: "border-box",
              background: `linear-gradient(160deg, ${rgba("#111d34", 0.96)}, ${rgba("#0c1526", 0.94)})`,
              border: `2px solid ${rgba("#24365a", 0.95)}`,
              boxShadow: "0 18px 44px rgba(0,0,0,0.42)",
              overflow: "hidden",
              display: "flex",
              flexDirection: "column",
              justifyContent: "space-between",
              opacity: 0.88 + 0.12 * a,
              transform: `translateY(${14 * (1 - a)}px)`,
            }}
          >
            <div style={{position: "absolute", left: 0, top: 0, width: 5, height: "100%", background: rgba(tone, 0.75)}} />
            <div style={{display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8}}>
              <div
                style={{
                  fontFamily: FONT,
                  fontSize: labelSize,
                  lineHeight: `${labelSize + 6}px`,
                  fontWeight: 700,
                  color: rgba(palette.sub, 0.95),
                  whiteSpace: "nowrap",
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                }}
              >
                {s.label}
              </div>
              {s.delta ? (
                <div
                  style={{
                    flex: "0 0 auto",
                    fontFamily: FONT,
                    fontSize: 24,
                    lineHeight: "32px",
                    fontWeight: 700,
                    padding: "2px 10px",
                    borderRadius: 8,
                    background: s.tone === "flat" ? rgba(palette.sub, 0.22) : tone,
                    color: s.tone === "flat" ? palette.ink : "#0f2418",
                    whiteSpace: "nowrap",
                  }}
                >
                  {s.delta}
                </div>
              ) : null}
            </div>
            <div
              style={{
                marginTop: 6,
                fontFamily: FONT,
                fontSize: valueSize,
                lineHeight: `${valueSize + 8}px`,
                fontWeight: 700,
                color: palette.ink,
                letterSpacing: -1.5,
                whiteSpace: "nowrap",
                overflow: "hidden",
                textShadow: "0 0 26px rgba(246,207,85,0.16)",
              }}
            >
              {s.value}
            </div>
          </div>
        );
      })}
    </div>
  );
};

/** 하단 흐르는 띠: 같은 문자열을 이어 붙여 끊김 없이 왼쪽으로 흐른다(전역 프레임 기준). */
const Ticker: React.FC<{rect: Rect; items: string[]; frame: number; palette: NewsPalette; size: number}> = ({
  rect,
  items,
  frame,
  palette,
  size,
}) => {
  const list = (items || []).filter(Boolean).slice(0, 8);
  if (!list.length) return null;
  const gapPx = 26;
  // 글자 폭은 추정치다 → 살짝 넓게 잡아 이음매에서 글자가 겹치지 않게 한다(주기는 이 값으로 고정해 끊김 없음).
  const unitW = Math.max(1, (textWidth(list.join("   "), size) + gapPx * list.length) * 1.06 + 40);
  const speed = 2.6;
  const offset = (speed * frame) % unitW;
  const copies = Math.ceil(rect[2] / unitW) + 2;
  return (
    <div
      style={{
        ...rectStyle(rect),
        overflow: "hidden",
        background: rgba(palette.bg, 0.94),
        borderTop: `2px solid ${rgba(palette.accent, 0.38)}`,
        boxSizing: "border-box",
      }}
    >
      {Array.from({length: copies}).map((_, c) => (
        <div
          key={c}
          style={{
            position: "absolute",
            left: c * unitW - offset,
            top: 0,
            height: "100%",
            display: "flex",
            alignItems: "center",
            whiteSpace: "nowrap",
          }}
        >
          {list.map((it, i) => (
            <React.Fragment key={`${c}-${i}`}>
              <span style={{width: gapPx, display: "inline-block", flex: "0 0 auto"}} />
              <span style={{fontFamily: FONT, fontSize: size, fontWeight: 700, color: rgba(palette.ink, 0.92), letterSpacing: -0.4}}>
                {it}
              </span>
            </React.Fragment>
          ))}
          <span style={{fontFamily: FONT, fontSize: Math.round(size * 0.52), color: palette.accent, marginLeft: gapPx, flex: "0 0 auto"}}>
            ◆
          </span>
        </div>
      ))}
      <div
        style={{
          position: "absolute",
          left: 0,
          top: 0,
          width: 90,
          height: "100%",
          background: `linear-gradient(90deg, ${rgba(palette.bg, 0.95)}, ${rgba(palette.bg, 0)})`,
        }}
      />
      <div
        style={{
          position: "absolute",
          right: 0,
          top: 0,
          width: 90,
          height: "100%",
          background: `linear-gradient(270deg, ${rgba(palette.bg, 0.95)}, ${rgba(palette.bg, 0)})`,
        }}
      />
    </div>
  );
};

/** 숫자·퍼센트는 강조색, 하락(−)은 경고색. 나머지는 본문색. */
const richText = (text: string, palette: NewsPalette) => {
  const parts = text.split(/([+\-−]?\d[\d.,]*(?:\s?%|배|조|억|만)?)/g).filter((t) => t !== "");
  return parts.map((token, i) => {
    if (/^[+\-−]?\d/.test(token)) {
      const down = /^[-−]/.test(token);
      return (
        <span key={i} style={{color: down ? lighten(palette.down || "#ff6b6b", 0.28) : palette.accent}}>
          {token}
        </span>
      );
    }
    return <React.Fragment key={i}>{token}</React.Fragment>;
  });
};

export {StoryGenNewsChart};
