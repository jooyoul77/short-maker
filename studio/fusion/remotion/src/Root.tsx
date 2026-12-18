import React from "react";
import {Composition} from "remotion";
import "./fonts";
import {FusionVideo} from "./FusionVideo";
import {Econ3DVideo} from "./three3d/Econ3DVideo";
import {StoryGenNews} from "./components/StoryGenNews";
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
  </>
);
