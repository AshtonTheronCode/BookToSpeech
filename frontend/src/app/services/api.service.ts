import { HttpClient, HttpErrorResponse, HttpEvent } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

export type BookStatus = 'new' | 'started' | 'finished';

/** Mirrors BookRead in backend/app/models.py - same snake_case names as the JSON. */
export interface BookRead {
  id: number;
  title: string;
  author: string | null;
  narrator: string | null;
  status: BookStatus;
  page_count: number | null;
  current_page: number;
  audio_position_seconds: number;
  last_opened_at: string | null;
  cover_url: string | null;
  total_duration_seconds: number | null;
  has_audio: boolean;
  has_book: boolean;
}

export interface TrackRead {
  id: number;
  order_index: number;
  duration_seconds: number | null;
  audio_url: string;
}

/** Mirrors BookDetail: everything the reader needs. */
export interface BookDetail extends BookRead {
  pdf_url: string | null;
  tracks: TrackRead[];
}

export interface Progress {
  current_page: number;
  /** Position on the whole-book timeline, across all audio files */
  audio_position_seconds: number;
}

export interface MarkerRead {
  id: number;
  page: number;
  audio_seconds: number;
  source: 'manual' | 'auto';
}

/** Mirrors SyncMap: page_starts[0] is when page 1 starts. Empty when sync isn't possible. */
export interface SyncMap {
  markers: MarkerRead[];
  page_starts: number[];
}

/** Mirrors AlignmentRead: the Whisper auto-sync job for one book. */
export interface AlignmentStatus {
  state: 'idle' | 'running' | 'done' | 'failed' | 'cancelled';
  progress: number; // 0 to 1
  message: string;
  markers_added: number;
}

export interface NoteRead {
  content: string;
  /** null until the note is saved for the first time */
  updated_at: string | null;
}

/** One highlight exactly as the PDF viewer serializes it - stored and handed back unchanged. */
export type HighlightData = Record<string, unknown> & { pageIndex: number; annotationType: number };

export interface BookChanges {
  title?: string;
  author?: string;
  narrator?: string;
}

/** FastAPI sends {"detail": "..."} for our own errors - show that text when there is one. */
export function errorMessage(err: unknown, fallback: string): string {
  const detail = (err as HttpErrorResponse | undefined)?.error?.detail;
  return typeof detail === 'string' ? detail : fallback;
}

export interface NewBook {
  title: string;
  bookFile: File | null;
  audioFiles: File[];
  cover: File | null;
  /** Instead of the three above: one zip with the PDF, audio and cover inside */
  zip: File | null;
}

// Relative URLs: the dev proxy (proxy.conf.json) forwards /api to FastAPI on port 8000
@Injectable({ providedIn: 'root' })
export class ApiService {
  private http = inject(HttpClient);

  getBooks(): Observable<BookRead[]> {
    return this.http.get<BookRead[]>('/api/books');
  }

  getBook(id: number): Observable<BookDetail> {
    return this.http.get<BookDetail>(`/api/books/${id}`);
  }

  updateBook(id: number, changes: BookChanges): Observable<BookRead> {
    return this.http.patch<BookRead>(`/api/books/${id}`, changes);
  }

  deleteBook(id: number): Observable<void> {
    return this.http.delete<void>(`/api/books/${id}`);
  }

  saveProgress(id: number, progress: Progress): Observable<BookRead> {
    return this.http.put<BookRead>(`/api/books/${id}/progress`, progress);
  }

  /**
   * For when the window is closing: a normal request would be cancelled,
   * but fetch with keepalive is allowed to finish after the page is gone.
   */
  saveProgressOnExit(id: number, progress: Progress): void {
    fetch(`/api/books/${id}/progress`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(progress),
      keepalive: true,
    });
  }

  getSync(id: number): Observable<SyncMap> {
    return this.http.get<SyncMap>(`/api/books/${id}/sync`);
  }

  addMarker(id: number, page: number, audioSeconds: number): Observable<SyncMap> {
    return this.http.post<SyncMap>(`/api/books/${id}/markers`, { page, audio_seconds: audioSeconds });
  }

  deleteMarker(id: number, markerId: number): Observable<SyncMap> {
    return this.http.delete<SyncMap>(`/api/books/${id}/markers/${markerId}`);
  }

  clearMarkers(id: number): Observable<SyncMap> {
    return this.http.delete<SyncMap>(`/api/books/${id}/markers`);
  }

  getAlignment(id: number): Observable<AlignmentStatus> {
    return this.http.get<AlignmentStatus>(`/api/books/${id}/alignment`);
  }

  startAlignment(id: number): Observable<AlignmentStatus> {
    return this.http.post<AlignmentStatus>(`/api/books/${id}/alignment`, null);
  }

  cancelAlignment(id: number): Observable<AlignmentStatus> {
    return this.http.delete<AlignmentStatus>(`/api/books/${id}/alignment`);
  }

  getHighlights(id: number): Observable<HighlightData[]> {
    return this.http.get<HighlightData[]>(`/api/books/${id}/highlights`);
  }

  saveHighlights(id: number, highlights: HighlightData[]): Observable<{ saved: number }> {
    return this.http.put<{ saved: number }>(`/api/books/${id}/highlights`, { highlights });
  }

  /** Last-chance save while the window closes (keepalive bodies are limited to 64 KB). */
  saveHighlightsOnExit(id: number, highlights: HighlightData[]): void {
    fetch(`/api/books/${id}/highlights`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ highlights }),
      keepalive: true,
    });
  }

  getNote(id: number): Observable<NoteRead> {
    return this.http.get<NoteRead>(`/api/books/${id}/note`);
  }

  saveNote(id: number, content: string): Observable<NoteRead> {
    return this.http.put<NoteRead>(`/api/books/${id}/note`, { content });
  }

  /** Last-chance save while the window closes (keepalive bodies are limited to 64 KB). */
  saveNoteOnExit(id: number, content: string): void {
    fetch(`/api/books/${id}/note`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ content }),
      keepalive: true,
    });
  }

  setStatus(id: number, status: BookStatus): Observable<BookRead> {
    return this.http.put<BookRead>(`/api/books/${id}/status`, { status });
  }

  // observe: 'events' reports upload progress as well as the final response
  addBook(book: NewBook): Observable<HttpEvent<BookRead>> {
    const form = new FormData();
    if (book.title.trim()) {
      form.append('title', book.title.trim());
    }
    if (book.bookFile) {
      form.append('book_file', book.bookFile);
    }
    for (const audio of book.audioFiles) {
      form.append('audio_files', audio); // repeated field name = a list in FastAPI
    }
    if (book.cover) {
      form.append('cover', book.cover);
    }
    if (book.zip) {
      form.append('book_zip', book.zip);
    }
    return this.http.post<BookRead>('/api/books', form, { reportProgress: true, observe: 'events' });
  }
}
