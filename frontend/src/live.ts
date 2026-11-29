import { post, request } from "./api";
import { escape } from "./ui";
import type { Recommendations } from "./types";

export interface LivePilot {
  id: string;
  level: number;
  cefr: string;
  title: string;
  support: Recommendations;
}

export class LiveConversation {
  constructor(
    private onError: (message: string) => void = message => console.error(message),
    private onModelChange: (model: string) => void = () => {},
  ) {}

  private peer: RTCPeerConnection | null = null;
  private channel: RTCDataChannel | null = null;
  private microphone: MediaStream | null = null;
  private audio = new Audio();
  private callId = "";
  private generation = 0;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private readyTimer: ReturnType<typeof setTimeout> | null = null;
  private connected = false;
  private ending = false;
  private responding = false;
  private muted = false;
  private entries = new Map<string, { role: string; text: string }>();
  private status = "Ready to call";
  private error = "";
  private host: HTMLElement | null = null;
  private pilot: LivePilot | null = null;
  private transcriptOpen = false;
  private models: string[] = [];
  private model = "";

  show(host: HTMLElement, pilot: LivePilot, models: string[], model: string): void {
    this.transcriptOpen = this.host?.querySelector<HTMLDetailsElement>("#live-transcript")?.open ?? this.transcriptOpen;
    this.host = host;
    this.pilot = pilot;
    this.models = models;
    this.model = model;
    this.paint();
  }

  private paint(): void {
    if (!this.host || !this.pilot) return;
    const transcript = this.host.querySelector<HTMLDetailsElement>("#live-transcript");
    const expanded = transcript?.open ?? this.transcriptOpen;
    const history = this.host.querySelector(".live-transcript");
    const historyTop = history?.scrollTop ?? 0;
    const follow = !history || history.scrollHeight - history.clientHeight - historyTop < 24;
    this.host.innerHTML = `<section class="content-page live-conversation">
      <span class="eyebrow">${escape(this.pilot.cefr)} · LEVEL ${this.pilot.level} · LIVE CONVERSATION</span>
      <h1>${escape(this.pilot.title)}</h1>
      <p>Speak naturally, interrupt when needed, and repeat a corrected phrase before continuing.</p>
      <label class="live-model-control" for="live-model-select">Live voice model
        <select id="live-model-select" class="outlined-input" ${this.peer || this.callId ? "disabled" : ""}>
          ${this.models.map(model => `<option value="${escape(model)}" ${model === this.model ? "selected" : ""}>${escape(model)}${model === "gpt-realtime-2.1-mini" ? " · Lower cost" : ""}</option>`).join("")}
        </select>
      </label>
      <p class="muted">Choose before starting a call. The header model is for turn-based lessons; cheaper models may differ in correction quality. Provider access is required.</p>
      <p class="muted">Microphone audio goes directly to OpenAI while connected. Live audio and transcripts are not saved by this app. This pilot does not count toward task completion. Calls end after 10 minutes; usage is billed by your provider.</p>
      <p role="status">${escape(this.status)}</p>
      ${this.error ? `<p class="error-banner" role="alert">${escape(this.error)}</p>` : ""}
      <div class="live-controls">
        <button class="primary" data-live="start" ${this.peer || this.callId ? "disabled" : ""}>Start call</button>
        <button class="secondary" data-live="mute" ${!this.connected ? "disabled" : ""}>${this.muted ? "Unmute" : "Mute"}</button>
        <button class="secondary" data-live="repeat" ${!this.connected || this.responding ? "disabled" : ""}>Repeat that</button>
        <button class="secondary" data-live="listen" ${!this.connected ? "disabled" : ""}>Enable sound</button>
        <button class="secondary" data-live="end" ${!this.peer && !this.callId ? "disabled" : ""}>End call</button>
      </div>
      <details id="live-transcript" ${expanded ? "open" : ""}><summary>Show conversation transcript</summary>
      <p class="muted">Transcription may differ from what the audio model heard. Spoken corrections appear in the coach transcript.</p>
      <div class="live-transcript">${[...this.entries.values()].map(item => `<article><strong>${item.role === "user" ? "You" : "French coach"}</strong><p lang="fr">${escape(item.text)}</p></article>`).join("")}</div></details>
      <p class="muted">AI can miss errors. Live speed is natural; the turn-based playback slider does not change this call.</p>
    </section>`;
    const updatedHistory = this.host.querySelector(".live-transcript");
    if (updatedHistory) updatedHistory.scrollTop = follow ? updatedHistory.scrollHeight : historyTop;
    const modelSelect = this.host.querySelector<HTMLSelectElement>("#live-model-select");
    if (modelSelect) modelSelect.onchange = () => {
      if (this.peer || this.callId) return;
      if (!this.models.includes(modelSelect.value)) {
        this.error = "Choose one of the available live voice models.";
        this.paint();
        return;
      }
      this.model = modelSelect.value;
      this.onModelChange(this.model);
    };
    this.host.querySelectorAll<HTMLButtonElement>("[data-live]").forEach(button => {
      button.onclick = () => {
        const action = button.dataset.live;
        if (action === "start") void this.start();
        if (action === "end") void this.end();
        if (action === "mute") {
          this.muted = !this.muted;
          this.status = this.muted ? "Connected · microphone muted" : "Your turn · microphone live";
          this.microphone?.getAudioTracks().forEach(track => { track.enabled = !this.muted; });
          this.paint();
        }
        if (action === "repeat") {
          this.send({ type: "conversation.item.create", item: {
            type: "message", role: "user", content: [{
              type: "input_text", text: "Répète ta dernière question ou correction, sans avancer la conversation.",
            }],
          } });
          this.send({ type: "response.create" });
        }
        if (action === "listen") void this.audio.play().catch(() => {
          this.error = "Sound could not start. Check browser audio permissions and retry.";
          this.paint();
        });
      };
    });
  }

  private send(event: object): void {
    if (this.channel?.readyState === "open") this.channel.send(JSON.stringify(event));
    else { this.error = "The voice connection is not ready. End the call and retry."; this.paint(); }
  }

  private event(raw: string): void {
    let event: unknown;
    try { event = JSON.parse(raw); }
    catch { this.error = "The voice provider sent an unreadable event."; this.paint(); return; }
    if (!event || typeof event !== "object" || !("type" in event)) return;
    const data = event as Record<string, unknown>;
    if (data.type === "session.created") {
      if (this.readyTimer) clearTimeout(this.readyTimer);
      this.readyTimer = null;
      this.connected = true;
      this.status = "Connected · your microphone is live";
      this.send({ type: "response.create" });
    }
    if (data.type === "response.created") this.responding = true;
    if (data.type === "response.done") {
      this.responding = false;
      this.status = this.muted ? "Connected · microphone muted" : "Your turn · microphone live";
      const response = data.response;
      if (response && typeof response === "object" && "status" in response && response.status === "failed") {
        this.error = "The voice response failed. Try speaking again or end the call.";
      }
    }
    if (data.type === "input_audio_buffer.speech_started") this.status = "Listening…";
    if (data.type === "input_audio_buffer.speech_stopped") this.status = "Coach is responding…";
    const user = data.type === "conversation.item.input_audio_transcription.completed";
    const assistant = data.type === "response.output_audio_transcript.delta"
      || data.type === "response.output_audio_transcript.done";
    if ((user || assistant) && typeof data.item_id === "string") {
      const key = `${data.item_id}:${String(data.content_index ?? 0)}`;
      const previous = this.entries.get(key);
      const text = typeof data.transcript === "string" ? data.transcript
        : typeof data.delta === "string" ? (previous?.text ?? "") + data.delta : "";
      if (text) this.entries.set(key, { role: user ? "user" : "assistant", text });
    }
    if (data.type === "conversation.item.input_audio_transcription.failed") {
      this.error = "A transcript could not be produced. You can still speak, or repeat your answer.";
    }
    if (data.type === "error") {
      this.error = "The voice provider reported a call error. End the call and retry.";
      console.warn("Realtime event error", data);
    }
    this.paint();
  }

  private async start(): Promise<void> {
    if (this.peer || this.callId || !this.pilot) return;
    const model = this.model;
    if (!this.models.includes(model)) {
      this.error = "Choose one of the available live voice models.";
      this.paint();
      return;
    }
    const generation = ++this.generation;
    this.entries.clear();
    this.transcriptOpen = false;
    this.error = "";
    this.status = "Connecting…";
    try {
      const peer = new RTCPeerConnection();
      this.peer = peer;
      this.paint();
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true },
      });
      if (generation !== this.generation) { stream.getTracks().forEach(track => track.stop()); return; }
      this.microphone = stream;
      this.muted = false;
      stream.getAudioTracks().forEach(track => peer.addTrack(track, stream));
      peer.ontrack = event => {
        this.audio.srcObject = new MediaStream([event.track]);
        void this.audio.play().catch(() => {
          this.error = "Select Enable sound to hear the coach.";
          this.paint();
        });
      };
      peer.onconnectionstatechange = () => {
        if (generation === this.generation && ["failed", "disconnected"].includes(peer.connectionState)) {
          this.error = "The live connection was lost. Ended microphone access; please retry.";
          void this.end();
        }
      };
      const channel = peer.createDataChannel("oai-events");
      this.channel = channel;
      channel.onmessage = event => { if (generation === this.generation) this.event(event.data); };
      channel.onclose = () => {
        if (generation === this.generation) { this.error = "The voice connection closed."; void this.end(); }
      };
      this.timer = setTimeout(() => {
        this.error = "The live connection timed out. Please retry.";
        void this.end();
      }, 90000);
      await peer.setLocalDescription(await peer.createOffer());
      if (peer.iceGatheringState !== "complete") {
        await new Promise<void>((resolve, reject) => {
          const timeout = setTimeout(() => {
            peer.removeEventListener("icegatheringstatechange", check);
            reject(new Error("Could not gather voice connection candidates."));
          }, 10000);
          function check(): void {
            if (peer.iceGatheringState === "complete") {
              clearTimeout(timeout);
              peer.removeEventListener("icegatheringstatechange", check);
              resolve();
            }
          }
          peer.addEventListener("icegatheringstatechange", check);
          check();
        });
      }
      if (generation !== this.generation) return;
      const sdp = peer.localDescription?.sdp;
      if (!sdp) throw new Error("Could not prepare the live connection.");
      const result = await post<{ id: string; sdp: string; max_seconds: number }>("/live-calls", {
        pilot_id: this.pilot.id, sdp, model,
      });
      if (generation !== this.generation) {
        await post(`/live-calls/${result.id}/end`);
        return;
      }
      this.callId = result.id;
      await peer.setRemoteDescription({ type: "answer", sdp: result.sdp });
      if (!this.connected) this.readyTimer = setTimeout(() => {
        this.error = "The voice channel did not become ready. Please retry.";
        void this.end();
      }, 15000);
      if (this.timer) clearTimeout(this.timer);
      if (this.readyTimer) clearTimeout(this.readyTimer);
      this.readyTimer = null;
      this.timer = setTimeout(() => {
        this.error = this.connected ? "" : "The voice channel never became ready.";
        this.status = "Practice time limit reached";
        void this.end();
      }, result.max_seconds * 1000);
    } catch (error) {
      if (generation === this.generation) {
        this.error = error instanceof Error ? error.message : "Could not start the live call.";
        await this.end();
      } else {
        console.error("Cancelled live connection cleanup failed", error);
      }
    }
  }

  async end(): Promise<void> {
    if (this.ending) return;
    ++this.generation;
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
    this.connected = false;
    this.responding = false;
    this.microphone?.getTracks().forEach(track => track.stop());
    this.microphone = null;
    this.channel?.close();
    this.channel = null;
    this.peer?.close();
    this.peer = null;
    this.audio.pause();
    this.audio.srcObject = null;
    this.status = "Call ended · microphone off";
    const id = this.callId;
    this.paint();
    if (id) {
      this.ending = true;
      try {
        await request(`/live-calls/${id}/end`, { method: "POST", keepalive: true });
        if (this.callId === id) this.callId = "";
      } catch (error) {
        this.error = `Microphone is off, but provider hangup is unconfirmed. Retry End call. ${error instanceof Error ? error.message : ""}`;
        if (!this.host) this.onError(this.error);
      } finally {
        this.ending = false;
      }
      this.paint();
    }
  }

  leave(): void {
    void this.end();
    this.host = null;
    this.entries.clear();
    this.transcriptOpen = false;
  }
}
