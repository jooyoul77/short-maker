import React from "react";
import {Composition} from "remotion";
import "./fonts";
import {FusionVideo} from "./FusionVideo";
import {Econ3DVideo} from "./three3d/Econ3DVideo";
import {StoryGenNews} from "./components/StoryGenNews";
import {ProductShots, ProductShotsProps} from "./components/ProductShots";
import {Props} from "./data";
import {NewsProps} from "./storygenNews";
import defaults from "./defaultProps.json";
import newsDefaults from "./storygenNewsDefaultProps.json";

const newsDefaultsTyped = newsDefaults as unknown as NewsProps;

export const RemotionRoot: React.FC = () => (
  <>
  <Composition
    id="FusionVideo"
    component={FusionVideo as React.FC<any>}
    width={1920}
    height={1080}
    fps={30}
    durationInFrames={569}
    defaultProps={defaults as unknown as Props}
    calculateMetadata={({props}) => ({durationInFrames: (props as Props).format.frames})}
  />
  <Composition id="Econ3D" component={Econ3DVideo} width={1920} height={1080} fps={30} durationInFrames={240} />
  {/* StoryGen 뉴스판 — 계약: storygen-studio/docs/specs/news_composition_contract.md (props: storygen_news_props_v1) */}
  <Composition
    id="StoryGenNews"
    component={StoryGenNews as React.FC<any>}
    width={newsDefaultsTyped.format.width}
    height={newsDefaultsTyped.format.height}
    fps={newsDefaultsTyped.format.fps}
    durationInFrames={newsDefaultsTyped.format.frames}
    defaultProps={newsDefaultsTyped}
    calculateMetadata={({props}) => {
      const news = props as unknown as NewsProps;
      const format = news?.format;
      return {
        durationInFrames: Math.max(1, Math.round(format?.frames ?? newsDefaultsTyped.format.frames)),
        width: format?.width ?? newsDefaultsTyped.format.width,
        height: format?.height ?? newsDefaultsTyped.format.height,
        fps: format?.fps ?? newsDefaultsTyped.format.fps,
      };
    }}
  />
  {/* 제품 쇼츠 기본 합성: 정지컷 켄번스(서브픽셀) + 외부 클립. props 는 studio/pipeline/product_engine.py 가 만든다 */}
  <Composition
    id="ProductShots"
    component={ProductShots as React.FC<any>}
    width={1080}
    height={1920}
    fps={30}
    durationInFrames={30}
    defaultProps={{width: 1080, height: 1920, fps: 30, shots: []} as ProductShotsProps}
    calculateMetadata={({props}) => {
      const p = props as unknown as ProductShotsProps;
      const total = (p.shots || []).reduce((a, s) => a + s.frames, 0);
      return {durationInFrames: Math.max(1, total), width: p.width, height: p.height, fps: p.fps};
    }}
  />
  </>
);
