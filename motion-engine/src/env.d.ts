/// <reference types="@revideo/vite-plugin/client" />
declare module '*?scene' {
  import type {FullSceneDescription} from '@revideo/core';
  const scene: FullSceneDescription;
  export default scene;
}
declare module '*.css';
