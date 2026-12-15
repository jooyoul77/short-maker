export type Rect = [number, number, number, number];
export type Motion = {id: string; from?: number; to?: number; at?: number | number[]; frames?: number[]; ramp?: number;
  easing?: string; period_frames?: number; scale?: number[]; speed_px_per_frame?: number; count?: number; target?: string};
export type El = {id: string; rect?: Rect; text?: string; [k: string]: any};
export type Cut = {id: string; type: string; frames: [number, number];
  background: {kind: string; asset: string; kenburns: [number, number]; scrim?: {color: string; opacity: number; bottom_gradient?: boolean}};
  elements: El[]; motion: Motion[]; copy_all: string[]; char_window?: [number, number]};
export type Palette = Record<string, string>;
export type Props = {
  id: string;
  format: {w: number; h: number; fps: number; frames: number; transition: {frames: number; from_frames: number[]}};
  facts: {items: any[]; allow_labels: string[]};
  style: {palette: Palette; type_scale_px: Record<string, number>; grid: any};
  cuts: Cut[];
  assets: Record<string, string>;
  anchor: Record<string, any>;
  audio: {file: string; sec: number};
  meta: Record<string, any>;
};
