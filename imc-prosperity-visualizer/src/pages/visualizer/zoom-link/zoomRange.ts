export interface ZoomWindow {
  start: number;
  end: number;
}

export function isFullRange(z: ZoomWindow): boolean {
  return z.start <= 0.0001 && z.end >= 99.9999;
}

export function clampZoomWindow(start: number, end: number): ZoomWindow {
  const s = Math.max(0, Math.min(100, start));
  let e = Math.max(0, Math.min(100, end));
  if (e <= s) {
    e = Math.min(100, s + 0.01);
  }
  return { start: s, end: e };
}

export function zoomWindowToTimestamps(z: ZoomWindow, xMin: number, xMax: number): { from: number; to: number } {
  const span = xMax - xMin || 1;
  return {
    from: xMin + (span * z.start) / 100,
    to: xMin + (span * z.end) / 100,
  };
}

export function zoomWindowToIntegerTimestamps(
  z: ZoomWindow,
  xMin: number,
  xMax: number,
): { from: number; to: number } {
  const raw = zoomWindowToTimestamps(z, xMin, xMax);
  return {
    from: Math.floor(raw.from),
    to: Math.ceil(raw.to),
  };
}

export function timestampsToZoomWindow(from: number, to: number, xMin: number, xMax: number): ZoomWindow {
  const span = xMax - xMin || 1;
  const start = ((from - xMin) / span) * 100;
  const end = ((to - xMin) / span) * 100;
  const s = Math.max(0, Math.min(100, start));
  let e = Math.max(0, Math.min(100, end));
  if (e <= s) {
    e = Math.min(100, s + 0.01);
  }
  return { start: s, end: e };
}
