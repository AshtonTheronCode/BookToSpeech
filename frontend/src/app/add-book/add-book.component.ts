import { HttpErrorResponse, HttpEventType } from '@angular/common/http';
import { Component, ElementRef, inject, output, signal, viewChild } from '@angular/core';

import { ApiService, BookRead } from '../services/api.service';

@Component({
  selector: 'app-add-book',
  templateUrl: './add-book.component.html',
  styleUrl: './add-book.component.scss',
})
export class AddBookComponent {
  private api = inject(ApiService);
  private dialog = viewChild.required<ElementRef<HTMLDialogElement>>('dialog');
  private form = viewChild.required<ElementRef<HTMLFormElement>>('form');

  /** Fires after a successful upload, like a C# event the parent subscribes to. */
  added = output<BookRead>();

  uploading = signal(false);
  progress = signal(0);
  error = signal<string | null>(null);

  open(): void {
    this.form().nativeElement.reset();
    this.error.set(null);
    this.progress.set(0);
    this.dialog().nativeElement.showModal();
  }

  close(): void {
    this.dialog().nativeElement.close();
  }

  // Esc normally closes a dialog - not while an upload is running
  onCancel(event: Event): void {
    if (this.uploading()) {
      event.preventDefault();
    }
  }

  upload(
    title: string,
    bookFiles: FileList | null,
    audioFiles: FileList | null,
    coverFiles: FileList | null,
    zipFiles: FileList | null,
  ): void {
    const bookFile = bookFiles?.[0] ?? null;
    const audio = Array.from(audioFiles ?? []);
    const cover = coverFiles?.[0] ?? null;
    const zip = zipFiles?.[0] ?? null;
    if (zip && (bookFile || audio.length > 0 || cover)) {
      this.error.set('Choose either one zip, or separate files - not both.');
      return;
    }
    if (!zip && !bookFile && audio.length === 0) {
      this.error.set('Choose a PDF, audio files, or both - or one zip with everything.');
      return;
    }

    this.uploading.set(true);
    this.error.set(null);
    this.api.addBook({ title, bookFile, audioFiles: audio, cover, zip }).subscribe({
      next: (event) => {
        if (event.type === HttpEventType.UploadProgress && event.total) {
          this.progress.set(Math.round((100 * event.loaded) / event.total));
        } else if (event.type === HttpEventType.Response && event.body) {
          this.uploading.set(false);
          this.close();
          this.added.emit(event.body);
        }
      },
      error: (err: HttpErrorResponse) => {
        this.uploading.set(false);
        this.error.set(describeError(err));
      },
    });
  }
}

// FastAPI sends {"detail": "..."} for our own 400s, so show that text when there is one
function describeError(err: HttpErrorResponse): string {
  if (typeof err.error?.detail === 'string') {
    return err.error.detail;
  }
  if (err.status === 0) {
    return 'Could not reach the server. Is uvicorn running?';
  }
  return `Upload failed (error ${err.status}).`;
}
