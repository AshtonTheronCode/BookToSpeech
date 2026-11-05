import { DatePipe } from '@angular/common';
import { Component, OnDestroy, OnInit, computed, inject, input, output, signal } from '@angular/core';
import { Marked, type TokenizerAndRendererExtension } from 'marked';

import { ApiService } from '../services/api.service';

const SAVE_DELAY_MS = 1000; // save once you've stopped typing for a second
const SECTIONS_TEMPLATE = '## Characters\n- \n\n## Cities\n- \n';

// A marked extension: "p.12", "p. 12" or "page 12" become links that jump the reader to that page
const pageLink: TokenizerAndRendererExtension = {
  name: 'pageLink',
  level: 'inline',
  // Where the next page reference might start, so marked knows where plain text ends
  start: (src) => src.match(/\b(?:p\.|page)\s?\d/i)?.index,
  tokenizer: (src) => {
    const match = /^(?:p\.|page)\s?(\d+)\b/i.exec(src);
    return match ? { type: 'pageLink', raw: match[0], page: Number(match[1]) } : undefined;
  },
  renderer: (token) => `<a class="page-link" href="#page-${token['page']}">${token.raw}</a>`,
};

// breaks: true - pressing Enter once starts a new line, like a normal notes app
const markdown = new Marked({ breaks: true, extensions: [pageLink] });

type SaveState = 'saved' | 'unsaved' | 'saving' | 'failed';

/** One running Markdown note per book, autosaved. */
@Component({
  selector: 'app-note-panel',
  imports: [DatePipe],
  templateUrl: './note-panel.component.html',
  styleUrl: './note-panel.component.scss',
  // Keep key presses inside the note. The PDF viewer's highlight tool listens on the whole
  // window and treats Backspace/Delete as "delete the selected highlight" (and Ctrl+Z, Ctrl+A
  // as its own undo/select-all). It only leaves <input> boxes alone, not <textarea>.
  host: { '(keydown)': '$event.stopPropagation()' },
})
export class NotePanelComponent implements OnInit, OnDestroy {
  private api = inject(ApiService);

  bookId = input.required<number>();
  /** A page link was clicked in the preview */
  openPage = output<number>();

  content = signal('');
  loaded = signal(false);
  loadFailed = signal(false);
  editing = signal(false);
  saveState = signal<SaveState>('saved');
  savedAt = signal<Date | null>(null);

  // Angular's [innerHTML] sanitizer removes anything dangerous (e.g. <script>) from the result
  html = computed(() => markdown.parse(this.content(), { async: false }));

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

  /** Clicks inside the preview: page links jump the reader instead of navigating. */
  onPreviewClick(event: MouseEvent): void {
    const link = (event.target as HTMLElement).closest('a.page-link');
    const page = Number(link?.getAttribute('href')?.replace('#page-', ''));
    if (link && page > 0) {
      event.preventDefault();
      this.openPage.emit(page);
    }
  }

  useSectionsTemplate(): void {
    this.setContent(SECTIONS_TEMPLATE);
  }

  onInput(event: Event): void {
    this.setContent((event.target as HTMLTextAreaElement).value);
  }

  private setContent(text: string): void {
    this.content.set(text);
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
