// Where a photo sits behind the portrait frame. zoom 1 = just covers the frame; x and y are the middle of the crop, 0..1 of the photo.
export interface Crop { zoom: number; x: number; y: number }
export const FRAME = { width: 832, height: 1216 } // the portrait's own shape, so nothing is cut off later
export const START: Crop = { zoom: 1, x: 0.5, y: 0.5 }

// The part of the photo inside the frame, in the photo's own pixels.
export function cropBox(photoWidth: number, photoHeight: number, crop: Crop) {
  const scale = Math.max(FRAME.width / photoWidth, FRAME.height / photoHeight) * crop.zoom
  const width = FRAME.width / scale
  const height = FRAME.height / scale
  return { left: crop.x * photoWidth - width / 2, top: crop.y * photoHeight - height / 2, width, height }
}

// Keeps the frame filled: it can never slide past the photo's edge.
export function clampCrop(photoWidth: number, photoHeight: number, crop: Crop): Crop {
  const zoom = Math.min(6, Math.max(1, crop.zoom))
  const { width, height } = cropBox(photoWidth, photoHeight, { ...crop, zoom })
  const keep = (v: number, half: number) => Math.min(1 - half, Math.max(half, v))
  return { zoom, x: keep(crop.x, width / photoWidth / 2), y: keep(crop.y, height / photoHeight / 2) }
}
