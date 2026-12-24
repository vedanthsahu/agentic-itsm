import { HttpClient, HttpHeaders } from '@angular/common/http';
import { Injectable } from '@angular/core';
import { lastValueFrom } from 'rxjs';
import { environment } from '../../../environments/environment';

@Injectable({
  providedIn: 'root'
})
export class VoiceSupportService {

  // private baseUrl = 'http://localhost:8000';
  private baseUrl = environment.apiUrl;

  constructor(private httpClient: HttpClient) { }

  // async uploadAndProcessAudio(audioBlob: Blob): Promise<{ transcript: string, answer: string, audio_base64: string }> {
  //   const formData = new FormData();
  //   formData.append('file', audioBlob, 'recording.wav');

  //   // 1️⃣ Transcribe
  //   const transcribe$ = this.httpClient.post<{ transcript: string }>(`${this.baseUrl}/transcribe`, formData);
  //   const { transcript } = await lastValueFrom(transcribe$);

  //   // 2️⃣ Ask OpenAI
  //   const headers = new HttpHeaders({ 'Content-Type': 'application/json' });
  //   const ask$ = this.httpClient.post<{ answer: string, audio_base64: string }>(
  //     `${this.baseUrl}/voice-search`,
  //     { question: transcript },
  //     { headers }
  //   );
  //   const { answer, audio_base64 } = await lastValueFrom(ask$);

  //   return { transcript, answer, audio_base64 };
  // }

  async uploadTranscriptionOnly(audioBlob: Blob): Promise<{ transcript: string }> {
    const formData = new FormData();
    formData.append('file', audioBlob, 'recording.wav');
  
    const transcribe$ = this.httpClient.post<{ transcript: string }>(`${this.baseUrl}/transcribe`, formData);
    return await lastValueFrom(transcribe$);
  }
  
  async sendTranscriptAndGetResponse(transcript: string): Promise<{ answer: string, audio_base64: string }> {
    const headers = new HttpHeaders({ 'Content-Type': 'application/json' });
    const ask$ = this.httpClient.post<{ answer: string, audio_base64: string }>(
      `${this.baseUrl}/voice-search`,
      { question: transcript },
      { headers }
    );
    return await lastValueFrom(ask$);
  }
}
