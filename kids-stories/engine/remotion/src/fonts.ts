import { continueRender, delayRender, staticFile } from "remotion";

export const AR_PRIMARY_FONT = '"KidsCairo", "Cairo", Tahoma, sans-serif';
export const AR_SOFT_FONT = '"KidsTajawal", "Tajawal", Tahoma, sans-serif';

let loaded = false;

export const ensureArabicFontsLoaded = () => {
  if (loaded || typeof document === "undefined" || typeof FontFace === "undefined") {
    return;
  }
  loaded = true;
  const handle = delayRender("Loading bundled Arabic OFL fonts");
  Promise.all([
    new FontFace("KidsCairo", `url(${staticFile("fonts/Cairo-Black.ttf")})`).load(),
    new FontFace("KidsTajawal", `url(${staticFile("fonts/Tajawal-Black.ttf")})`).load(),
  ])
    .then((faces) => {
      faces.forEach((f) => document.fonts.add(f));
      continueRender(handle);
    })
    .catch(() => {
      continueRender(handle);
    });
};
