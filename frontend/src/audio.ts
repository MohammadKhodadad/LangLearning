export class VoiceRecorder {
  private recorder: MediaRecorder | null = null;
  private stream: MediaStream | null = null;
  private chunks: Blob[] = [];
  private limitTimer: ReturnType<typeof setTimeout> | null = null;

  static supported(): boolean {
    return typeof navigator.mediaDevices?.getUserMedia === "function"
      && typeof globalThis.MediaRecorder !== "undefined";
  }

  async start(onStop: (audio: Blob) => void, onError: (message: string) => void, maxSeconds = 60): Promise<void> {
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const mimeType = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"]
      .find((type) => MediaRecorder.isTypeSupported(type));
    try {
      this.recorder = new MediaRecorder(this.stream, mimeType ? { mimeType } : {});
      this.chunks = [];
      this.recorder.ondataavailable = (event) => {
        if (event.data.size) this.chunks.push(event.data);
      };
      this.recorder.onstop = () => {
        const audio = new Blob(this.chunks, { type: this.recorder?.mimeType ?? "audio/webm" });
        this.release();
        if (audio.size) onStop(audio);
        else onError("The recording was empty. Please try again.");
      };
      this.recorder.onerror = () => {
        if (this.recorder) {
          this.recorder.onstop = null;
          this.recorder.ondataavailable = null;
        }
        this.release();
        onError("Recording failed. Check your microphone or use text input.");
      };
      this.recorder.start();
      this.limitTimer = setTimeout(() => this.stop(), maxSeconds * 1000);
    } catch (error) {
      this.release();
      throw error;
    }
  }

  stop(): void {
    if (this.recorder?.state === "recording") this.recorder.stop();
  }

  cancel(): void {
    if (this.recorder) {
      this.recorder.onstop = null;
      this.recorder.ondataavailable = null;
      if (this.recorder.state === "recording") this.recorder.stop();
    }
    this.release();
  }

  private release(): void {
    if (this.limitTimer) clearTimeout(this.limitTimer);
    this.limitTimer = null;
    this.stream?.getTracks().forEach((track) => track.stop());
    this.stream = null;
  }
}
