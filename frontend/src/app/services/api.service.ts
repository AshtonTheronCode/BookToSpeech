import { HttpClient, HttpEvent } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

export type BookStatus = 'new' | 'started' | 'finished';

/** Mirrors BookRead in backend/app/models.py - same snake_case names as the JSON. */
export interface BookRead {
  id: number;
  title: string;
  author: string | null;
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

export interface NewBook {
  title: string;
  bookFile: File | null;
  audioFiles: File[];
  cover: File | null;
}

// Relative URLs: the dev proxy (proxy.conf.json) forwards /api to FastAPI on port 8000
@Injectable({ providedIn: 'root' })
export class ApiService {
  private http = inject(HttpClient);

  getBooks(): Observable<BookRead[]> {
    return this.http.get<BookRead[]>('/api/books');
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
    return this.http.post<BookRead>('/api/books', form, { reportProgress: true, observe: 'events' });
  }
}
