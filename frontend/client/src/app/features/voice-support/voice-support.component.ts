import { CommonModule } from '@angular/common';
import { AfterViewInit, Component, OnDestroy, OnInit } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Socket } from 'ngx-socket-io';
import { HeaderComponent } from '../../core/components/header/header.component';
import { AuthService } from '../../core/services/auth.service';
import { filter, take, tap } from 'rxjs';
import { User } from '../../core/models/loginResponse.interface';

// The voice server (backend/api/listen.py) streams 16-bit mono PCM at this rate.
const REPLY_SAMPLE_RATE = 24000;

const SOCKET_EVENTS = [
  'connect', 'connected', 'user_speech_start', 'user_transcription', 'processing_started',
  'answer_text', 'tts_started', 'audio_chunk', 'stop_audio_playback', 'listening_ready',
  'call_ended', 'error', 'disconnect', 'connect_error',
];

@Component({
  selector: 'app-voice-support',
  standalone: true,
  imports: [CommonModule, FormsModule, HeaderComponent],
  templateUrl: './voice-support.component.html',
  styleUrl: './voice-support.component.scss'
})
export class VoiceSupportComponent implements OnInit, OnDestroy {
  status = 'idle';
  statusText = 'Ready to connect';

  user: User | null = null
  isTyping = false

  sessionId = '';
  socketId = '';

  chatLog: { type: string; text: string }[] = [];

  // Audio state
  mediaStream: MediaStream | null = null;
  audioContext: AudioContext | null = null;
  workletNode: AudioWorkletNode | null = null;
  isListening = false;
  inConversation = false;

  // Reply playback
  playbackContext: AudioContext | null = null;
  playingSources = new Set<AudioBufferSourceNode>();
  nextPlaybackTime = 0;

  // User bubbles still waiting for their transcript, oldest first
  pendingUserMessages: { type: string; text: string }[] = [];

  constructor(private socket: Socket, private authService: AuthService) { }

  ngOnInit(): void {
    this.chatLog.push({
      type: 'system',
      text: 'Hi! I am your voice assistant. Tap the microphone to speak.',
    })

    this.authService.currentUser$.pipe(
      filter((user) => !!user),
      take(1),
      tap((user) => {
        this.user = user
        this.sessionId = this.user.session_id
        this.connect()
      })
    ).subscribe()
  }

  ngOnDestroy(): void {
    this.disconnect();
  }


  connect() {
    if (!this.socket.ioSocket?.connected) {
      this.socket.ioSocket.auth = {
        session_id: this.user?.session_id ?? ''
      }
      this.socket.connect();
    }
    this.updateStatus('idle', 'Connecting...');
    this.registerSocketListeners();
  }

  disconnect() {
    this.stopListening();
    if (this.socket) this.socket.disconnect();
    this.updateStatus('idle', 'Disconnected');
  }

  registerSocketListeners() {
    // The socket is shared by the whole app, so drop listeners from an earlier connect() or visit.
    SOCKET_EVENTS.forEach((event) => this.socket.removeAllListeners(event));

    this.socket.on('connect', () => {
      this.socketId = this.socket.ioSocket.id;
      // this.addMessage('system', '✓ Connected');
      this.updateStatus('connected', 'Connected');
    });

    this.socket.on('connected', (data: any) => {
      this.sessionId = data.session_id;
      //this.addMessage('system', '✓ Session established');
      this.updateStatus('connected', 'Connected');
    });

    // Reserve the user's place in the chat: the transcript can arrive after the reply has started.
    this.socket.on('user_speech_start', () => {
      const message = { type: 'user', text: '…' };
      this.pendingUserMessages.push(message);
      this.chatLog.push(message);
      this.scrollToEnd();
    });

    this.socket.on('user_transcription', (data: any) => {
      const message = this.pendingUserMessages.shift();
      if (!data.data) {
        this.chatLog = this.chatLog.filter((entry) => entry !== message);
      } else if (message) {
        message.text = data.data;
      } else {
        this.addMessage('user', data.data);
      }
    });

    this.socket.on('processing_started', () => {
      this.updateStatus('thinking', '🤔 AI Thinking...');
      this.isTyping = true;
    });

    this.socket.on('answer_text', (data: any) => {
      this.addMessage('ai', data.data);
      this.isTyping = false;
    });

    this.socket.on('tts_started', () => {
      this.isTyping = false;
    });

    this.socket.on('audio_chunk', (chunk: ArrayBuffer) => this.playChunk(chunk));

    this.socket.on('stop_audio_playback', () => this.stopPlayback());

    this.socket.on('listening_ready', () => this.showListeningIfIdle());

    this.socket.on('call_ended', () => {
      this.endConversation();
      this.addSystemMsg('Call ended.');
    });

    this.socket.on('error', (data: any) => {
      this.addSystemMsg(`❌ Error: ${data.message}`)
      this.updateStatus('error', 'Error');
    });

    // Often the short-lived login has expired. Once it is renewed, the next automatic attempt succeeds.
    this.socket.on('connect_error', () => this.authService.checkLogin());

    this.socket.on('disconnect', (reason: string) => {
      this.stopListening();
      this.updateStatus('idle', 'Disconnected');
      this.addSystemMsg('❌ Disconnected')
      // The server ends a call when the login has ended
      if (reason === 'io server disconnect') this.authService.checkLogin();
    });
  }

  hasLastSystemMsg(text: string) {
    const lastChat = this.chatLog[this.chatLog.length - 1]
    return lastChat.type === 'system' && lastChat.text === text
  }

  addSystemMsg(systemMsg: string) {
    if (!this.hasLastSystemMsg(systemMsg)) {
      this.addMessage('system', systemMsg);
    }
  }

  addMessage(type: string, text: string) {
    this.chatLog.push({ type, text });
    this.scrollToEnd();
  }

  scrollToEnd() {
    setTimeout(() => {
      const log = document.getElementById('chat-log');
      if (log) log.scrollTop = log.scrollHeight;
    });
  }

  updateStatus(status: string, text: string) {
    this.status = status;
    this.statusText = text;
  }


  async startListening() {
    if (!this.socket.ioSocket.connected) {
      this.addMessage('system', '❌ Not connected.');
      this.connect()
      return;
    }
    if (this.isListening) return;

    try {
      this.mediaStream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          sampleRate: 16000,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true
        }
      });

      this.audioContext = new AudioContext({ sampleRate: 16000 });
      this.playbackContext = new AudioContext({ sampleRate: REPLY_SAMPLE_RATE });

      const workletCode = `
        class PCMProcessor extends AudioWorkletProcessor {
          process(inputs) {
            const input = inputs[0][0];
            if (!input) return true;
            const pcm16 = new Int16Array(input.length);
            for (let i = 0; i < input.length; i++) {
              const s = Math.max(-1, Math.min(1, input[i]));
              pcm16[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
            }
            this.port.postMessage(pcm16.buffer, [pcm16.buffer]);
            return true;
          }
        }
        registerProcessor('pcm-processor', PCMProcessor);
      `;
      const blob = new Blob([workletCode], { type: 'application/javascript' });
      const url = URL.createObjectURL(blob);
      await this.audioContext.audioWorklet.addModule(url);

      const source = this.audioContext.createMediaStreamSource(this.mediaStream);

      this.workletNode = new AudioWorkletNode(this.audioContext, 'pcm-processor');
      this.workletNode.port.onmessage = (event) => {
        this.socket.emit('audio_data', event.data);
      };

      source.connect(this.workletNode);
      this.workletNode.connect(this.audioContext.destination);

      this.isListening = true;
      this.inConversation = true;

      this.socket.emit('start_listening');

      this.updateStatus('listening', '🎤 Listening...');
      //this.addMessage('system', '🎤 Microphone active');
    } catch (err: any) {
      this.addMessage('system', `❌ Microphone error: ${err.message}`);
    }
  }

  stopListening() {
    if (!this.isListening) return;

    this.stopPlayback();
    if (this.playbackContext) this.playbackContext.close();
    if (this.audioContext) this.audioContext.close();
    if (this.mediaStream) this.mediaStream.getTracks().forEach(t => t.stop());

    this.socket.emit('stop_listening');

    this.audioContext = null;
    this.playbackContext = null;
    this.mediaStream = null;
    this.isTyping = false;
    this.isListening = false;
    this.inConversation = false;

    this.updateStatus('connected', 'Connected');
  }

  endConversation() {
    this.stopListening();
  }

  /** Plays each chunk as it arrives, directly after the previous one. */
  playChunk(chunk: ArrayBuffer) {
    const context = this.playbackContext;
    const sampleCount = Math.floor(chunk.byteLength / 2);
    if (!context || sampleCount === 0) return;

    const pcm = new Int16Array(chunk, 0, sampleCount);
    const buffer = context.createBuffer(1, sampleCount, REPLY_SAMPLE_RATE);
    const samples = buffer.getChannelData(0);
    for (let i = 0; i < sampleCount; i++) samples[i] = pcm[i] / 0x8000;

    const source = context.createBufferSource();
    source.buffer = buffer;
    source.connect(context.destination);
    source.onended = () => {
      // Sources removed by stopPlayback() also end; they must not change the status.
      if (this.playingSources.delete(source)) this.showListeningIfIdle();
    };

    const startTime = Math.max(context.currentTime, this.nextPlaybackTime);
    source.start(startTime);
    this.nextPlaybackTime = startTime + buffer.duration;
    this.playingSources.add(source);
    this.updateStatus('speaking', '🔊 AI Speaking...');
  }

  stopPlayback() {
    const sources = [...this.playingSources];
    this.playingSources.clear();
    sources.forEach((source) => source.stop());
    this.nextPlaybackTime = 0;
    this.showListeningIfIdle();
  }

  showListeningIfIdle() {
    if (this.isListening && !this.isTyping && this.playingSources.size === 0) {
      this.updateStatus('listening', '🎤 Listening...');
    }
  }
}
