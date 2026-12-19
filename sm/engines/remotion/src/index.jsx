import React from "react";
import { registerRoot, Composition, AbsoluteFill, useCurrentFrame, interpolate } from "remotion";

const Sample = ({ title, lines }) => {
  const f = useCurrentFrame();
  const per = 45;
  const i = Math.min(lines.length - 1, Math.floor(f / per));
  const op = interpolate(f % per, [0, 8], [0, 1], { extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ background: "#101828", color: "#fff", justifyContent: "center", alignItems: "center", fontFamily: "sans-serif" }}>
      <div style={{ fontSize: 64, fontWeight: 800, position: "absolute", top: 220 }}>{title}</div>
      <div style={{ fontSize: 88, fontWeight: 700, opacity: op, textAlign: "center", padding: 60 }}>{lines[i]}</div>
    </AbsoluteFill>
  );
};

const Root = () => (
  <Composition id="Sample" component={Sample} durationInFrames={135} fps={30} width={1080} height={1920}
    defaultProps={{ title: "샘플", lines: ["하나"] }} />
);
registerRoot(Root);
