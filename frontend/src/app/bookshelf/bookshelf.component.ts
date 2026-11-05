import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import { AddBookComponent } from '../add-book/add-book.component';
import { ApiService, BookRead, BookStatus } from '../services/api.service';

type Tab = 'all' | BookStatus;

@Component({
  selector: 'app-bookshelf',
  imports: [AddBookComponent, RouterLink],
  templateUrl: './bookshelf.component.html',
  styleUrl: './bookshelf.component.scss',
})
export class BookshelfComponent implements OnInit {
  private api = inject(ApiService);

  readonly tabs: { value: Tab; label: string }[] = [
    { value: 'all', label: 'ALL' },
    { value: 'new', label: 'NEW' },
    { value: 'started', label: 'STARTED' },
    { value: 'finished', label: 'FINISHED' },
  ];

  books = signal<BookRead[]>([]);
  tab = signal<Tab>('all');
  loadError = signal<string | null>(null);

  // Filtering happens in the browser, so switching tabs needs no request.
  // computed() re-runs automatically whenever books() or tab() changes.
  visibleBooks = computed(() => {
    const tab = this.tab();
    return tab === 'all' ? this.books() : this.books().filter((book) => book.status === tab);
  });

  ngOnInit(): void {
    this.loadBooks();
  }

  loadBooks(): void {
    this.api.getBooks().subscribe({
      next: (books) => {
        this.books.set(books);
        this.loadError.set(null);
      },
      error: () => this.loadError.set('Could not reach the BookToSpeech server. Is uvicorn running?'),
    });
  }

  onBookAdded(): void {
    // Show ALL so the new book is visible, and reload so the API's sort order is kept
    this.tab.set('all');
    this.loadBooks();
  }

  countFor(tab: Tab): number {
    return tab === 'all' ? this.books().length : this.books().filter((book) => book.status === tab).length;
  }

  /** 0-100: audio position when there's audio (more precise), otherwise the page. */
  progressPercent(book: BookRead): number {
    if (book.status === 'finished') {
      return 100;
    }
    if (book.total_duration_seconds) {
      return Math.round((100 * book.audio_position_seconds) / book.total_duration_seconds);
    }
    if (book.page_count && book.page_count > 1) {
      return Math.round((100 * (book.current_page - 1)) / (book.page_count - 1));
    }
    return 0;
  }

  formatDuration(seconds: number | null): string | null {
    if (seconds === null) {
      return null;
    }
    const totalMinutes = Math.round(seconds / 60);
    const hours = Math.floor(totalMinutes / 60);
    const minutes = totalMinutes % 60;
    return hours > 0 ? `${hours} h ${minutes} min` : `${minutes} min`;
  }
}
