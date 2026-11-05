import { Component, OnDestroy, OnInit, inject, signal } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { NgxExtendedPdfViewerModule } from 'ngx-extended-pdf-viewer';

import { ApiService, BookDetail, BookStatus, Progress } from '../services/api.service';
import { AudioPlayerComponent } from './audio-player/audio-player.component';

const SAVE_INTERVAL_MS = 5000; // at most 5 seconds lost on a crash
const PAGE_SAVE_DELAY_MS = 1000; // flicking through pages saves once, after you stop

@Component({
  selector: 'app-reader',
  imports: [NgxExtendedPdfViewerModule, RouterLink, AudioPlayerComponent],
  templateUrl: './reader.component.html',
  styleUrl: './reader.component.scss',
})
export class ReaderComponent implements OnInit, OnDestroy {
  private api = inject(ApiService);
  private bookId = Number(inject(ActivatedRoute).snapshot.paramMap.get('id'));

  book = signal<BookDetail | null>(null);
  loadError = signal<string | null>(null);
  saveFailed = signal(false);
  page = signal(1);
  status = signal<BookStatus>('new');

  private audioPosition = 0;
  private lastSaved: Progress | null = null;
  // The viewer reports page 1 while it starts up - ignore pages until it has loaded
  private pdfReady = false;
  private saveTimer?: ReturnType<typeof setInterval>;
  private pageSaveTimer?: ReturnType<typeof setTimeout>;

  // An arrow function keeps `this` pointing at the component when the browser calls it
  private onWindowClosing = () => {
    if (this.book()) {
      this.api.saveProgressOnExit(this.bookId, this.currentProgress());
    }
  };

  ngOnInit(): void {
    this.api.getBook(this.bookId).subscribe({
      next: (book) => {
        this.page.set(book.current_page);
        this.status.set(book.status);
        this.audioPosition = book.audio_position_seconds;
        this.lastSaved = this.currentProgress();
        this.book.set(book);
      },
      error: () => this.loadError.set('This book could not be loaded. Is the server running?'),
    });
    this.saveTimer = setInterval(() => this.save(), SAVE_INTERVAL_MS);
    window.addEventListener('pagehide', this.onWindowClosing);
  }

  ngOnDestroy(): void {
    clearInterval(this.saveTimer);
    clearTimeout(this.pageSaveTimer);
    window.removeEventListener('pagehide', this.onWindowClosing);
    this.save(); // leaving the reader, e.g. "Back to shelf"
  }

  onPdfLoaded(): void {
    this.pdfReady = true;
  }

  onPageChange(page: number | undefined): void {
    if (!this.pdfReady || page === undefined) {
      return;
    }
    this.page.set(page);
    clearTimeout(this.pageSaveTimer);
    this.pageSaveTimer = setTimeout(() => this.save(), PAGE_SAVE_DELAY_MS);
  }

  onAudioPosition(seconds: number): void {
    this.audioPosition = seconds;
  }

  onAudioFinished(): void {
    this.save(); // straight away, so the book is marked finished
  }

  toggleFinished(): void {
    const next: BookStatus = this.status() === 'finished' ? 'started' : 'finished';
    this.api.setStatus(this.bookId, next).subscribe((saved) => this.status.set(saved.status));
  }

  private currentProgress(): Progress {
    return {
      current_page: this.page(),
      audio_position_seconds: Math.round(this.audioPosition * 10) / 10,
    };
  }

  private save(): void {
    if (!this.book()) {
      return;
    }
    const progress = this.currentProgress();
    const unchanged =
      this.lastSaved !== null &&
      progress.current_page === this.lastSaved.current_page &&
      progress.audio_position_seconds === this.lastSaved.audio_position_seconds;
    if (unchanged) {
      return; // paused and not turning pages: nothing to send
    }

    this.lastSaved = progress;
    this.api.saveProgress(this.bookId, progress).subscribe({
      next: (saved) => {
        this.status.set(saved.status); // may have become started or finished
        this.saveFailed.set(false);
      },
      error: () => {
        this.lastSaved = null; // try again on the next tick
        this.saveFailed.set(true);
      },
    });
  }
}
