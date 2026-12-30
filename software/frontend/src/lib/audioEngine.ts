/**
 * Web Audio engine for Gemini Live:
 * - Captures microphone audio and resamples to 16,000 Hz 16-bit signed LE mono PCM
 * - Streams 24,000 Hz 16-bit signed LE mono PCM playback with instant flush on barge-in
 */

const INPUT_TARGET_RATE = 16000;
const OUTPUT_SOURCE_RATE = 24000;
const WORKLET_CODE = `
class PcmCaptureProcessor extends AudioWorkletProcessor {
  process(inputs) {
    const channel = inputs[0]?.[0];
    if (channel && channel.length > 0) {
      this.port.postMessage(channel.slice(0));
    }
    return true;
  }
}
registerProcessor('rova-pcm-capture', PcmCaptureProcessor);
`;

function downsampleToInt16Pcm(input: Float32Array, sourceRate: number, targetRate: number): Int16Array {
  if (sourceRate === targetRate) {
    const out = new Int16Array(input.length);
    for (let i = 0; i < input.length; i += 1) {
      const clamped = Math.max(-1, Math.min(1, input[i]));
      out[i] = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff;
    }
    return out;
  }

  const ratio = sourceRate / targetRate;
  const outLength = Math.max(1, Math.floor(input.length / ratio));
  const out = new Int16Array(outLength);

  for (let i = 0; i < outLength; i += 1) {
    const start = Math.floor(i * ratio);
    const end = Math.min(input.length, Math.floor((i + 1) * ratio));
    let sum = 0;
    const count = Math.max(1, end - start);
    for (let j = start; j < end; j += 1) {
      sum += input[j];
    }
    const avg = Math.max(-1, Math.min(1, sum / count));
    out[i] = avg < 0 ? avg * 0x8000 : avg * 0x7fff;
  }
  return out;
}

function computeRms(samples: Float32Array): number {
  let sum = 0;
  for (let i = 0; i < samples.length; i += 1) {
    sum += samples[i] * samples[i];
  }
  return Math.min(1, Math.sqrt(sum / Math.max(1, samples.length)) * 4.5);
}

export class RovaAudioEngine {
  private captureCtx: AudioContext | null = null;
  private playbackCtx: AudioContext | null = null;
  private mediaStream: MediaStream | null = null;
  private sourceNode: MediaStreamAudioSourceNode | null = null;
  private workletNode: AudioWorkletNode | null = null;
  private fallbackNode: ScriptProcessorNode | null = null;
  private workletBlobUrl: string | null = null;

  private activeSources: AudioBufferSourceNode[] = [];
  private nextPlayTime = 0;
  private micMuted = false;

  /** Call inside a user click/tap handler so mobile browsers unlock audio playback. */
  async unlockPlayback(): Promise<void> {
    if (!this.playbackCtx) {
      this.playbackCtx = new AudioContext();
    }
    if (this.playbackCtx.state === 'suspended') {
      await this.playbackCtx.resume();
    }
  }

  setMicMuted(muted: boolean): void {
    this.micMuted = muted;
  }

  async startMic(
    onPcmChunk: (chunk: ArrayBuffer) => void,
    onLevel?: (level: number) => void,
  ): Promise<void> {
    if (this.mediaStream) return;
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error('Mic requires HTTPS or localhost');
    }

    await this.unlockPlayback();

    this.mediaStream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
      video: false,
    });

    const ctx = new AudioContext();
    if (ctx.state === 'suspended') {
      await ctx.resume();
    }
    this.captureCtx = ctx;
    const source = ctx.createMediaStreamSource(this.mediaStream);
    this.sourceNode = source;

    const handleSamples = (floatSamples: Float32Array) => {
      if (this.micMuted) {
        onLevel?.(0);
        return;
      }
      onLevel?.(computeRms(floatSamples));
      const pcm16 = downsampleToInt16Pcm(floatSamples, ctx.sampleRate, INPUT_TARGET_RATE);
      onPcmChunk(pcm16.buffer as ArrayBuffer);
    };

    if (ctx.audioWorklet) {
      try {
        const blob = new Blob([WORKLET_CODE], { type: 'application/javascript' });
        this.workletBlobUrl = URL.createObjectURL(blob);
        await ctx.audioWorklet.addModule(this.workletBlobUrl);
        const worklet = new AudioWorkletNode(ctx, 'rova-pcm-capture');
        worklet.port.onmessage = (event: MessageEvent<Float32Array>) => {
          handleSamples(event.data);
        };
        source.connect(worklet);
        this.workletNode = worklet;
        return;
      } catch {
        // Fallback below if worklet is blocked
      }
    }

    const processor = ctx.createScriptProcessor(2048, 1, 1);
    processor.onaudioprocess = (event: AudioProcessingEvent) => {
      handleSamples(event.inputBuffer.getChannelData(0));
    };
    source.connect(processor);
    processor.connect(ctx.destination);
    this.fallbackNode = processor;
  }

  stopMic(): void {
    this.workletNode?.disconnect();
    this.workletNode = null;
    this.fallbackNode?.disconnect();
    this.fallbackNode = null;
    this.sourceNode?.disconnect();
    this.sourceNode = null;

    if (this.workletBlobUrl) {
      URL.revokeObjectURL(this.workletBlobUrl);
      this.workletBlobUrl = null;
    }
    if (this.mediaStream) {
      for (const track of this.mediaStream.getTracks()) {
        track.stop();
      }
      this.mediaStream = null;
    }
    if (this.captureCtx) {
      void this.captureCtx.close();
      this.captureCtx = null;
    }
  }

  /** Enqueue raw 24,000 Hz 16-bit signed LE mono PCM bytes from Gemini. */
  playPcm24k(buffer: ArrayBuffer): void {
    if (buffer.byteLength < 2) return;
    if (!this.playbackCtx) {
      this.playbackCtx = new AudioContext();
    }
    const ctx = this.playbackCtx;
    if (ctx.state === 'suspended') {
      void ctx.resume();
    }

    const sampleCount = Math.floor(buffer.byteLength / 2);
    if (sampleCount === 0) return;

    const int16 = new Int16Array(buffer, 0, sampleCount);
    const audioBuffer = ctx.createBuffer(1, sampleCount, OUTPUT_SOURCE_RATE);
    const channel = audioBuffer.getChannelData(0);
    for (let i = 0; i < sampleCount; i += 1) {
      channel[i] = int16[i] / 32768;
    }

    const node = ctx.createBufferSource();
    node.buffer = audioBuffer;
    node.connect(ctx.destination);

    const now = ctx.currentTime;
    const startAt = Math.max(now + 0.015, this.nextPlayTime);
    this.nextPlayTime = startAt + audioBuffer.duration;

    this.activeSources.push(node);
    node.onended = () => {
      this.activeSources = this.activeSources.filter((item) => item !== node);
    };
    node.start(startAt);
  }

  /** Immediately cancel all queued/playing speaker audio (barge-in or E-STOP). */
  flushPlayback(): void {
    for (const source of this.activeSources) {
      try {
        source.stop();
        source.disconnect();
      } catch {
        // Ignore already-stopped nodes
      }
    }
    this.activeSources = [];
    this.nextPlayTime = 0;
  }

  dispose(): void {
    this.stopMic();
    this.flushPlayback();
    if (this.playbackCtx) {
      void this.playbackCtx.close();
      this.playbackCtx = null;
    }
  }
}
