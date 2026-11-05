import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnDestroy, OnInit, computed, inject, signal, viewChild } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { NgxExtendedPdfViewerModule } from 'ngx-extended-pdf-viewer';

import { NotePanelComponent } from '../note-panel/note-panel.component';
import {
  AlignmentStatus,
  ApiService,
  BookDetail,
  BookStatus,
  MarkerRead,
  Progress,
  SyncMap,
} from '../services/api.service';
import { AudioPlayerComponent } from './audio-player/audio-player.component';
import { pageAt, startOfPage } from './sync';
import { formatTime } from './timeline';

const SAVE_INTERVAL_MS = 5000; // at most 5 seconds lost on a crash
const PAGE_SAVE_DELAY_MS = 1000; // flicking through pages saves once, after you stop
const UNDO_VISIBLE_MS = 8000; // how long "Marker saved - Undo" stays on screen
const AUTO_SYNC_POLL_MS = 2000; // how often to ask the server how far Whisper is
const FOLLOW_SETTING_KEY = 'bts.followAudio';
const NOTE_OPEN_SETTING_KEY = 'bts.noteOpen';

// localStorage can be blocked (private windows, strict settings), so never let it break the reader
function readSetting(key: string, fallback: boolean): boolean {
  try {
    const value = localStorage.getItem(key);
    return value === null ? fallback : value === 'true';
  } catch {
    return fallback;
  }
}

function writeSetting(key: string, on: boolean): void {
  try {
    localStorage.setItem(key, String(on));
  } catch {
    // not remembered this time - nothing else breaks
  }
}

@Component({
  selector: 'app-reader',
  imports: [NgxExtendedPdfViewerModule, RouterLink, AudioPlayerComponent, NotePanelComponent],
  templateUrl: './reader.component.html',
  styleUrl: './reader.component.scss',
  // Listen to keys on the whole window, like a global KeyDown handler
  host: { '(window:keydown)': 'onKeyDown($event)' },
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
  markers = signal<MarkerRead[]>([]);
  markerFailed = signal(false);
  followAudio = signal(readSetting(FOLLOW_SETTING_KEY, true));
  noteOpen = signal(readSetting(NOTE_OPEN_SETTING_KEY, false));
  showMarkers = signal(false);
  /** The marker just placed, offered for Undo for a few seconds */
  lastMarker = signal<MarkerRead | null>(null);
  canSync = computed(() => this.pageStarts().length > 0);

  // Whisper auto-sync (Phase 8)
  autoSync = signal<AlignmentStatus | null>(null);
  autoSyncError = signal<string | null>(null);
  autoSyncRunning = computed(() => this.autoSync()?.state === 'running');
  autoSyncPercent = computed(() => Math.round((this.autoSync()?.progress ?? 0) * 100));

  readonly formatTime = formatTime;
  private player = viewChild(AudioPlayerComponent);
  private undoTimer?: ReturnType<typeof setTimeout>;
  private autoSyncTimer?: ReturnType<typeof setInterval>;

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
          // Whisper may still be working on this book from before
          this.api.getAlignment(this.bookId).subscribe((status) => this.applyAutoSync(status));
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
    clearTimeout(this.undoTimer);
    clearInterval(this.autoSyncTimer); // Whisper keeps working on the server; we just stop asking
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
    this.userTurnedTo(page); // a page we didn't set: the user turned it in the viewer
  }

  /** The arrow buttons and arrow keys. They only turn pages - they never create markers. */
  turnPage(step: number): void {
    const pageCount = this.book()?.page_count ?? 1;
    const page = Math.min(Math.max(1, this.page() + step), pageCount);
    if (page !== this.page()) {
      this.userTurnedTo(page);
    }
  }

  onKeyDown(event: KeyboardEvent): void {
    // Leave arrow keys alone in form fields: they move the seek bar and the speed list
    const target = event.target as HTMLElement;
    const inField = ['INPUT', 'SELECT', 'TEXTAREA'].includes(target.tagName);
    if (inField || event.altKey || event.ctrlKey || event.metaKey || !this.book()?.pdf_url) {
      return;
    }
    if (event.key === 'ArrowLeft') {
      this.turnPage(-1);
      event.preventDefault();
    } else if (event.key === 'ArrowRight') {
      this.turnPage(1);
      event.preventDefault();
    }
  }

  private userTurnedTo(page: number): void {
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
    writeSetting(FOLLOW_SETTING_KEY, this.followAudio());
    if (this.followAudio()) {
      this.onAudioPosition(this.audioPosition); // jump to the audio's page right away
    }
  }

  toggleNote(): void {
    this.noteOpen.update((open) => !open);
    writeSetting(NOTE_OPEN_SETTING_KEY, this.noteOpen());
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
        this.offerUndo(map.markers.find((marker) => marker.page === next) ?? null);
      },
      error: () => this.markerFailed.set(true),
    });
  }

  /** Removes the marker just placed and turns back to the page before it. */
  undoMarker(): void {
    const marker = this.lastMarker();
    if (!marker) {
      return;
    }
    this.lastMarker.set(null);
    this.page.set(Math.max(1, marker.page - 1)); // turned by us: the audio stays put
    this.api.deleteMarker(this.bookId, marker.id).subscribe((map) => this.applySyncMap(map));
  }

  deleteMarker(marker: MarkerRead): void {
    this.api.deleteMarker(this.bookId, marker.id).subscribe((map) => this.applySyncMap(map));
  }

  clearMarkers(): void {
    const count = this.markers().length;
    const message =
      `Remove all ${count} markers for this book, manual and auto? ` +
      'Pages go back to being spread evenly over the audio.';
    if (count > 0 && confirm(message)) {
      this.api.clearMarkers(this.bookId).subscribe((map) => this.applySyncMap(map));
    }
  }

  startAutoSync(): void {
    this.autoSyncError.set(null);
    this.api.startAlignment(this.bookId).subscribe({
      next: (status) => this.applyAutoSync(status),
      // 409: Whisper is busy with another book; 400: this book can't be synced
      error: (err: HttpErrorResponse) =>
        this.autoSyncError.set(typeof err.error?.detail === 'string' ? err.error.detail : 'Auto-sync could not start.'),
    });
  }

  cancelAutoSync(): void {
    this.api.cancelAlignment(this.bookId).subscribe((status) => this.applyAutoSync(status));
  }

  /** Shows a status and polls while the job runs. When it finishes, loads the new markers. */
  private applyAutoSync(status: AlignmentStatus): void {
    const wasRunning = this.autoSyncRunning();
    this.autoSync.set(status);
    if (status.state === 'running' && this.autoSyncTimer === undefined) {
      this.autoSyncTimer = setInterval(
        () => this.api.getAlignment(this.bookId).subscribe((next) => this.applyAutoSync(next)),
        AUTO_SYNC_POLL_MS,
      );
    } else if (status.state !== 'running') {
      clearInterval(this.autoSyncTimer);
      this.autoSyncTimer = undefined;
      if (wasRunning && status.state === 'done') {
        this.api.getSync(this.bookId).subscribe((map) => this.applySyncMap(map));
      }
    }
  }

  private offerUndo(marker: MarkerRead | null): void {
    this.lastMarker.set(marker);
    clearTimeout(this.undoTimer);
    this.undoTimer = setTimeout(() => this.lastMarker.set(null), UNDO_VISIBLE_MS);
  }

  private applySyncMap(map: SyncMap): void {
    this.pageStarts.set(map.page_starts);
    this.markers.set(map.markers);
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
