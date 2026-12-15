import {continueRender, delayRender, staticFile} from "remotion";
import {loadFont} from "@remotion/fonts";

const h = delayRender("fonts");
Promise.all([
  loadFont({family: "Malgun", url: staticFile("fonts/malgun.ttf"), weight: "400"}),
  loadFont({family: "Malgun", url: staticFile("fonts/malgunbd.ttf"), weight: "700"}),
]).then(() => continueRender(h)).catch((e) => { throw e; });
