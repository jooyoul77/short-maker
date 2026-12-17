import React from "react";
import {Composition} from "remotion";
import "./fonts";
import {FusionVideo} from "./FusionVideo";
import {Econ3DVideo} from "./three3d/Econ3DVideo";
import {Props} from "./data";
import defaults from "./defaultProps.json";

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
  </>
);
