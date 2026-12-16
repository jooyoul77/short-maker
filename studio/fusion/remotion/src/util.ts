import {CSSProperties} from "react";
import {Easing, interpolate} from "remotion";
import {Cut, El, Motion, Rect} from "./data";

export const FONT = "Malgun, 'Malgun Gothic', sans-serif";

export const ease = (n?: string) =>
  n === "ease_out_back" ? Easing.out(Easing.back(1.7))
  : n === "ease_out" ? Easing.out(Easing.cubic)
  : n === "ease_in_out" ? Easing.inOut(Easing.cubic)
  : Easing.linear;

export const mo = (cut: Cut, id: string): Motion => {
  const m = cut.motion.find((x) => x.id === id);
  if (!m) throw new Error(`motion ${id} missing in ${cut.id}`);
  return m;
};
export const el = (cut: Cut, id: string): El => {
  const e = cut.elements.find((x) => x.id === id);
  if (!e) throw new Error(`element ${id} missing in ${cut.id}`);
  return e;
};
export const hasEl = (cut: Cut, id: string) => cut.elements.some((x) => x.id === id);

const CL = {extrapolateLeft: "clamp", extrapolateRight: "clamp"} as const;
export const prog = (f: number, m: {from?: number; to?: number; easing?: string}) =>
  interpolate(f, [m.from as number, m.to as number], [0, 1], {...CL, easing: ease(m.easing)});
export const lin = (f: number, a: number, b: number, o0 = 0, o1 = 1) => interpolate(f, [a, b], [o0, o1], CL);

export const abs = (r: Rect): CSSProperties => ({position: "absolute", left: r[0], top: r[1], width: r[2], height: r[3]});

export const outlined = (px: number, ink: string): CSSProperties => ({
  WebkitTextStroke: `${px}px ${ink}`, paintOrder: "stroke fill" as any, strokeLinejoin: "round" as any,
});

export const skin = (props: any): Record<string, any> =>
  ((props?.style?.skins ?? {})[props?.theme ?? "info"] ?? {});
