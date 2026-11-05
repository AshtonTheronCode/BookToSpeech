import { Component, ElementRef, inject, input, output, signal, viewChild } from '@angular/core';
import { Router } from '@angular/router';

import { ApiService, BookRead, errorMessage } from '../services/api.service';

/** Edit a book's title, author and narrator - or delete the book. */
@Component({
  selector: 'app-edit-book',
  templateUrl: './edit-book.component.html',
  styleUrl: './edit-book.component.scss',
})
export class EditBookComponent {
  private api = inject(ApiService);
  private router = inject(Router);
  private dialog = viewChild.required<ElementRef<HTMLDialogElement>>('dialog');

  book = input.required<BookRead>();
  saved = output<BookRead>();

  // The form only exists while open, so every opening starts from the current values
  isOpen = signal(false);
  busy = signal(false);
  error = signal<string | null>(null);

  open(): void {
    this.error.set(null);
    this.isOpen.set(true);
    this.dialog().nativeElement.showModal();
  }

  close(): void {
    this.dialog().nativeElement.close(); // fires (close), which hides the form
  }

  save(title: string, author: string, narrator: string): void {
    if (!title.trim()) {
      this.error.set("The title can't be empty.");
      return;
    }
    this.busy.set(true);
    this.api.updateBook(this.book().id, { title, author, narrator }).subscribe({
      next: (book) => {
        this.busy.set(false);
        this.saved.emit(book);
        this.close();
      },
      error: (err) => {
        this.busy.set(false);
        this.error.set(errorMessage(err, 'The changes could not be saved. Is the server running?'));
      },
    });
  }

  deleteBook(): void {
    const message =
      `Delete "${this.book().title}" from your library?\n\n` +
      'This removes its copied files, markers, note and highlights. The original files you uploaded from are not touched.';
    if (!confirm(message)) {
      return;
    }
    this.busy.set(true);
    this.api.deleteBook(this.book().id).subscribe({
      next: () => {
        this.close();
        this.router.navigate(['/']); // back to the shelf - this book no longer exists
      },
      error: (err) => {
        this.busy.set(false);
        this.error.set(errorMessage(err, 'The book could not be deleted. Is the server running?'));
      },
    });
  }
}
