/**
 * Mobile-friendly browser camera helper for Live Vision (~1 FPS <= 640px JPEG) and 1-tap snapshots.
 */

export type CameraFacing = 'environment' | 'user';

export function hasCameraSupport(): boolean {
  return Boolean(navigator.mediaDevices?.getUserMedia);
}

export async function startCameraStream(facing: CameraFacing = 'environment'): Promise<MediaStream> {
  if (!navigator.mediaDevices?.getUserMedia) {
    throw new Error('Camera requires HTTPS or localhost');
  }

  try {
    return await navigator.mediaDevices.getUserMedia({
      video: {
        facingMode: { ideal: facing },
        width: { ideal: 640, max: 1280 },
        height: { ideal: 480, max: 720 },
      },
      audio: false,
    });
  } catch {
    // Fallback to any available webcam (e.g. desktop without rear camera)
    return navigator.mediaDevices.getUserMedia({
      video: { width: { ideal: 640 }, height: { ideal: 480 } },
      audio: false,
    });
  }
}

export function stopCameraStream(stream: MediaStream | null): void {
  if (!stream) return;
  for (const track of stream.getTracks()) {
    track.stop();
  }
}

let sharedCanvas: HTMLCanvasElement | null = null;

export function captureJpegBase64(
  video: HTMLVideoElement | null,
  maxWidth = 640,
  quality = 0.72,
): string | null {
  if (!video || video.readyState < 2 || video.videoWidth === 0 || video.videoHeight === 0) {
    return null;
  }

  const scale = Math.min(1, maxWidth / video.videoWidth);
  const width = Math.max(1, Math.round(video.videoWidth * scale));
  const height = Math.max(1, Math.round(video.videoHeight * scale));

  if (!sharedCanvas) {
    sharedCanvas = document.createElement('canvas');
  }
  sharedCanvas.width = width;
  sharedCanvas.height = height;

  const ctx = sharedCanvas.getContext('2d');
  if (!ctx) return null;
  ctx.drawImage(video, 0, 0, width, height);

  const dataUrl = sharedCanvas.toDataURL('image/jpeg', quality);
  const commaIdx = dataUrl.indexOf(',');
  return commaIdx >= 0 ? dataUrl.slice(commaIdx + 1) : dataUrl;
}
