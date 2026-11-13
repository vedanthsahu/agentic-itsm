import { CommonModule } from '@angular/common';
import { AfterViewInit, Component, OnDestroy, OnInit } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Socket } from 'ngx-socket-io';
import { HeaderComponent } from '../../core/components/header/header.component';
import { AuthService } from '../../core/services/auth.service';
import { filter, take, tap } from 'rxjs';
import { User } from '../../core/models/loginResponse.interface';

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
  userEmail = '';

  chatLog: { type: string; text: string }[] = [];

  // Audio state
  mediaStream: MediaStream | null = null;
  audioContext: AudioContext | null = null;
  workletNode: AudioWorkletNode | null = null;
  isListening = false;
  inConversation = false;
  isPlayingAudio = false;
  audioQueue: Blob[] = [];
  audioChunkCount = 0;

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
        this.userEmail = this.user.user_email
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
        user_email: this.user?.user_email ?? '',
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

    this.socket.on('user_question', (data: any) => {
      this.addMessage('user', data.data);
      this.updateStatus('thinking', '🤔 AI Thinking...');
      this.isTyping = true
    });

    this.socket.on('answer_text', (data: any) => {
      this.addMessage('ai', data.data);
      this.isTyping = false
    });

    this.socket.on('tts_info', (data: any) => {
      // sample rate info if needed
    });

    this.socket.on('tts_started', () => {
      this.addSystemMsg('🔊 Generating speech...')
      this.isTyping = false;
    });

    this.socket.on('audio_chunk', (chunk: ArrayBuffer) => {
      const blob = new Blob([chunk], { type: 'audio/wav' });
      this.audioQueue.push(blob);
    });

    this.socket.on('tts_finished', () => {
      this.addSystemMsg('🔊 Playing AI response...')
      this.playAudioQueue();
      this.isTyping = false
    });

    this.socket.on('listening_ready', () => {
      if (this.isListening && this.inConversation) {
        this.updateStatus('listening', '🎤 Listening...');
        this.addMessage('system', '👂 Ready for next question');
      }
    });

    this.socket.on('error', (data: any) => {
      this.addSystemMsg(`❌ Error: ${data.message}`)
      this.updateStatus('error', 'Error');
    });

    this.socket.on('disconnect', () => {
      this.updateStatus('idle', 'Disconnected');
      this.addSystemMsg('❌ Disconnected')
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

    if (this.audioContext) this.audioContext.close();
    if (this.mediaStream) this.mediaStream.getTracks().forEach(t => t.stop());

    this.socket.emit('stop_listening');

    this.audioContext = null;
    this.mediaStream = null;
    this.isListening = false;
    this.inConversation = false;

    this.updateStatus('connected', 'Connected');
  }

  endConversation() {
    this.stopListening();
  }

  playAudioQueue() {
    if (this.isPlayingAudio || this.audioQueue.length === 0) return;

    this.isPlayingAudio = true;
    this.updateStatus('speaking', '🔊 AI Speaking...');

    const blob = this.audioQueue.shift();
    if (!blob) return
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);

    audio.onended = () => {
      URL.revokeObjectURL(url);
      this.isPlayingAudio = false;

      if (this.audioQueue.length > 0) {
        this.playAudioQueue();
      } else if (this.isListening) {
        this.updateStatus('listening', '🎤 Listening...');
      }
    };

    audio.play();
  }
}
