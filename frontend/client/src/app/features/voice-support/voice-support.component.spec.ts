import { ComponentFixture, TestBed } from '@angular/core/testing';
import { NO_ERRORS_SCHEMA } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Socket } from 'ngx-socket-io';
import { of } from 'rxjs';

import { AuthService } from '../../core/services/auth.service';
import { VoiceSupportComponent } from './voice-support.component';

/** Stands in for the shared app socket. `receive` acts as the server. */
class FakeSocket {
  ioSocket: any = { connected: false, id: 'socket-1' };
  emitted: string[] = [];
  private listeners: Record<string, ((data?: any) => void)[]> = {};

  connect() { this.ioSocket.connected = true; }
  disconnect() { this.ioSocket.connected = false; }
  emit(event: string) { this.emitted.push(event); }
  on(event: string, listener: (data?: any) => void) { (this.listeners[event] ??= []).push(listener); }
  removeAllListeners(event: string) { delete this.listeners[event]; }
  receive(event: string, data?: any) { (this.listeners[event] ?? []).forEach((listener) => listener(data)); }
}

describe('VoiceSupportComponent', () => {
  let component: VoiceSupportComponent;
  let fixture: ComponentFixture<VoiceSupportComponent>;
  let socket: FakeSocket;
  let checkLogin: jasmine.Spy;

  const texts = (type: string) => component.chatLog.filter((m) => m.type === type).map((m) => m.text);

  beforeEach(async () => {
    socket = new FakeSocket();
    checkLogin = jasmine.createSpy('checkLogin');
    await TestBed.configureTestingModule({
      imports: [VoiceSupportComponent],
      providers: [
        { provide: Socket, useValue: socket },
        { provide: AuthService, useValue: { currentUser$: of({ user_email: 'user@example.com', session_id: 's1' }), checkLogin } },
      ],
    })
      .overrideComponent(VoiceSupportComponent, { set: { imports: [CommonModule], schemas: [NO_ERRORS_SCHEMA] } })
      .compileComponents();

    fixture = TestBed.createComponent(VoiceSupportComponent);
    component = fixture.componentInstance;
    fixture.detectChanges();
  });

  it('shows the question before the answer, even when its transcript arrives last', () => {
    socket.receive('user_speech_start', {});
    socket.receive('answer_text', { data: 'Try restarting it.' });
    socket.receive('user_transcription', { data: 'My printer is stuck' });

    expect(component.chatLog.slice(1).map((m) => m.text)).toEqual(['My printer is stuck', 'Try restarting it.']);
  });

  it('removes the placeholder when nothing was said', () => {
    socket.receive('user_speech_start', {});
    socket.receive('user_transcription', { data: '' });

    expect(texts('user')).toEqual([]);
  });

  it('does not tell the server who is calling, because the login does', () => {
    expect(socket.ioSocket.auth).toEqual({ session_id: 's1' });
  });

  it('checks the login when the server refuses or ends the connection', () => {
    socket.receive('disconnect', 'io client disconnect');
    socket.receive('disconnect', 'transport close');
    expect(checkLogin).not.toHaveBeenCalled();
    socket.receive('disconnect', 'io server disconnect');
    expect(checkLogin).toHaveBeenCalledTimes(1);
    socket.receive('connect_error');
    expect(checkLogin).toHaveBeenCalledTimes(2);
  });

  it('does not duplicate messages after reconnecting', () => {
    component.connect();
    socket.receive('answer_text', { data: 'Hello' });

    expect(texts('ai')).toEqual(['Hello']);
  });

  it('plays 16-bit chunks one after another and stops when interrupted', () => {
    component.isListening = true;
    component.playbackContext = new AudioContext({ sampleRate: 24000 });
    const oneTenthSecond = new Int16Array(2400).buffer;

    socket.receive('audio_chunk', oneTenthSecond);
    const endOfFirst = component.nextPlaybackTime;
    socket.receive('audio_chunk', oneTenthSecond);

    expect(component.playingSources.size).toBe(2);
    expect(component.nextPlaybackTime - endOfFirst).toBeCloseTo(0.1, 3);
    expect(component.status).toBe('speaking');

    socket.receive('stop_audio_playback');

    expect(component.playingSources.size).toBe(0);
    expect(component.status).toBe('listening');
  });

  it('stops listening when the server ends the call', () => {
    component.isListening = true;
    socket.receive('call_ended', { data: 'Call ended by user.' });

    expect(component.isListening).toBeFalse();
    expect(socket.emitted).toContain('stop_listening');
  });
});
