import { DatePipe } from '@angular/common';
import { Component, OnDestroy, OnInit, computed, inject, input, signal } from '@angular/core';
import { marked } from 'marked';

import { ApiService } from '../services/api.service';

const SAVE_DELAY_MS = 1000; // save once you've stopped typing for a second

type SaveState = 'saved' | 'unsaved' | 'saving' | 'failed';

/** One running Markdown note per book, autosaved. */
@Component({
  selector: 'app-note-panel',
  imports: [DatePipe],
  templateUrl: './note-panel.component.html',
  styleUrl: './note-panel.component.scss',
})
export class NotePanelComponent implements OnInit, OnDestroy {
  private api = inject(ApiService);

  bookId = input.required<number>();

  content = signal('');
  loaded = signal(false);
  loadFailed = signal(false);
  editing = signal(false);
  saveState = signal<SaveState>('saved');
  savedAt = signal<Date | null>(null);

  // breaks: true - pressing Enter once starts a new line, like a normal notes app.
  // Angular's [innerHTML] sanitizer removes anything dangerous (e.g. <script>) from the result.
  html = computed(() => marked.parse(this.content(), { breaks: true, async: false }));

  private lastSaved = '';
  private saveTimer?: ReturnType<typeof setTimeout>;

  private onWindowClosing = () => {
    if (this.loaded() && this.content() !== this.lastSaved) {
      this.api.saveNoteOnExit(this.bookId(), this.content());
    }
  };

  ngOnInit(): void {
    this.api.getNote(this.bookId()).subscribe({
      next: (note) => {
        this.content.set(note.content);
        this.lastSaved = note.content;
        this.savedAt.set(note.updated_at ? new Date(note.updated_at) : null);
        this.editing.set(note.content === ''); // empty note: start typing straight away
        this.loaded.set(true);
      },
      error: () => this.loadFailed.set(true),
    });
    window.addEventListener('pagehide', this.onWindowClosing);
  }

  ngOnDestroy(): void {
    clearTimeout(this.saveTimer);
    window.removeEventListener('pagehide', this.onWindowClosing);
    this.save(); // panel closed or reader left: don't lose the last words
  }

  onInput(event: Event): void {
    this.content.set((event.target as HTMLTextAreaElement).value);
    this.saveState.set('unsaved');
    // Debounce: every key press restarts the timer, so it only fires after a pause
    clearTimeout(this.saveTimer);
    this.saveTimer = setTimeout(() => this.save(), SAVE_DELAY_MS);
  }

  save(): void {
    const text = this.content();
    // Never save before the note has loaded - that would overwrite it with an empty one
    if (!this.loaded() || text === this.lastSaved) {
      return;
    }
    this.saveState.set('saving');
    this.api.saveNote(this.bookId(), text).subscribe({
      next: (note) => {
        this.lastSaved = text;
        this.savedAt.set(note.updated_at ? new Date(note.updated_at) : new Date());
        // If more was typed while this save was on its way, that part is still unsaved
        this.saveState.set(this.content() === text ? 'saved' : 'unsaved');
      },
      error: () => this.saveState.set('failed'),
    });
  }
}
