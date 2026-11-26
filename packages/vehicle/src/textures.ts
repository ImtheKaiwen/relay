import { ClampToEdgeWrapping, LinearFilter, LinearMipmapLinearFilter, MirroredRepeatWrapping, NearestFilter, RepeatWrapping, Texture } from "three";
import type { GLTFLoaderPlugin, GLTFParser } from "three/examples/jsm/loaders/GLTFLoader.js";

/*
 * GLTFLoader opens embedded images through a blob: URL, which the release CSP blocks. This plugin
 * decodes them straight from the bytes with createImageBitmap(Blob): no URL, so nothing to allow.
 */

const WRAP: Record<number, typeof RepeatWrapping | typeof ClampToEdgeWrapping | typeof MirroredRepeatWrapping> = {
  33071: ClampToEdgeWrapping,
  33648: MirroredRepeatWrapping,
  10497: RepeatWrapping,
};

interface Json {
  textures?: { source?: number; sampler?: number }[];
  images?: { bufferView?: number; mimeType?: string }[];
  samplers?: { magFilter?: number; minFilter?: number; wrapS?: number; wrapT?: number }[];
}

export function cspSafeTextures(parser: GLTFParser): GLTFLoaderPlugin {
  const decoded = new Map<number, Promise<Texture>>();
  const load = async (index: number): Promise<Texture> => {
    const json = parser.json as Json;
    const definition = json.textures?.[index];
    const image = definition?.source === undefined ? undefined : json.images?.[definition.source];
    if (image?.bufferView === undefined) throw new Error("texture without embedded image");
    const bytes = (await parser.getDependency("bufferView", image.bufferView)) as ArrayBuffer;
    const bitmap = await createImageBitmap(new Blob([bytes], { type: image.mimeType ?? "image/png" }), {
      premultiplyAlpha: "none",
      colorSpaceConversion: "none",
    });
    const texture = new Texture(bitmap);
    const sampler = (definition?.sampler === undefined ? undefined : json.samplers?.[definition.sampler]) ?? {};
    texture.flipY = false;
    texture.magFilter = sampler.magFilter === 9728 ? NearestFilter : LinearFilter;
    texture.minFilter = sampler.minFilter === 9728 ? NearestFilter : LinearMipmapLinearFilter;
    texture.wrapS = WRAP[sampler.wrapS ?? 10497] ?? RepeatWrapping;
    texture.wrapT = WRAP[sampler.wrapT ?? 10497] ?? RepeatWrapping;
    texture.anisotropy = 4;
    texture.needsUpdate = true;
    return texture;
  };
  return {
    name: "RELAY_csp_safe_textures",
    loadTexture(index: number) {
      let texture = decoded.get(index);
      if (!texture) {
        texture = load(index);
        decoded.set(index, texture);
      }
      return texture;
    },
  };
}
