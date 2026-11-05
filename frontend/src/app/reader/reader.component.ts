import { Component, OnDestroy, OnInit, computed, inject, signal, viewChild } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { NgxExtendedPdfViewerModule } from 'ngx-extended-pdf-viewer';

import { ApiService, BookDetail, BookStatus, Progress, SyncMap } from '../services/api.service';
import { AudioPlayerComponent } from './audio-player/audio-player.component';
import { pageAt, startOfPage } from './sync';

const SAVE_INTERVAL_MS = 5000; // at most 5 seconds lost on a crash
const PAGE_SAVE_DELAY_MS = 1000; // flicking through pages saves once, after you stop
const FOLLOW_SETTING_KEY = 'bts.followAudio';

// localStorage can be blocked (private windows, strict settings), so never let it break the reader
function readFollowSetting(): boolean {
  try {
    return localStorage.getItem(FOLLOW_SETTING_KEY) !== 'false'; // on unless switched off
  } catch {
    return true;
  }
}

function writeFollowSetting(on: boolean): void {
  try {
    localStorage.setItem(FOLLOW_SETTING_KEY, String(on));
  } catch {
    // not remembered this time - nothing else breaks
  }
}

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

  // Sync (Phase 5): only for books with both a PDF and audio
  pageStarts = signal<number[]>([]);
  markerCount = signal(0);
  markerFailed = signal(false);
  followAudio = signal(readFollowSetting());
  canSync = computed(() => this.pageStarts().length > 0);

  private player = viewChild(AudioPlayerComponent);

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
        if (book.has_book && book.has_audio) {
          this.api.getSync(this.bookId).subscribe((map) => this.applySyncMap(map));
        }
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

  /**
   * The viewer reports every page change - including the ones we caused.
   * Whenever we turn the page ourselves we set `page` first, so the viewer's report
   * matches it and is ignored here. That breaks the loop: audio -> page -> audio -> ...
   */
  onPageChange(page: number | undefined): void {
    if (!this.pdfReady || page === undefined || page === this.page()) {
      return;
    }
    // A page we didn't set: the user turned it
    this.page.set(page);
    if (this.followAudio() && this.canSync()) {
      this.player()?.seekTo(startOfPage(this.pageStarts(), page));
    }
    clearTimeout(this.pageSaveTimer);
    this.pageSaveTimer = setTimeout(() => this.save(), PAGE_SAVE_DELAY_MS);
  }

  /** Called on every position change: playback, skips and seeks, forwards or backwards. */
  onAudioPosition(seconds: number): void {
    this.audioPosition = seconds;
    if (this.followAudio() && this.canSync() && this.pdfReady) {
      const page = pageAt(this.pageStarts(), seconds);
      if (page !== this.page()) {
        this.page.set(page); // the viewer follows through its [page] binding
      }
    }
  }

  toggleFollow(): void {
    this.followAudio.update((on) => !on);
    writeFollowSetting(this.followAudio());
    if (this.followAudio()) {
      this.onAudioPosition(this.audioPosition); // jump to the audio's page right away
    }
  }

  /** "The narrator has just started the next page." */
  markNextPage(): void {
    const pageCount = this.book()?.page_count ?? 0;
    const next = this.page() + 1;
    if (next > pageCount) {
      return;
    }
    this.page.set(next); // turned by us, so the audio stays where it is
    this.api.addMarker(this.bookId, next, this.audioPosition).subscribe({
      next: (map) => {
        this.applySyncMap(map);
        this.markerFailed.set(false);
      },
      error: () => this.markerFailed.set(true),
    });
  }

  private applySyncMap(map: SyncMap): void {
    this.pageStarts.set(map.page_starts);
    this.markerCount.set(map.markers.length);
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
