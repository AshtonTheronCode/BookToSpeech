import { Routes } from '@angular/router';

import { BookshelfComponent } from './bookshelf/bookshelf.component';

export const routes: Routes = [
  { path: '', component: BookshelfComponent },
  // Lazy-loaded: the PDF viewer is big, so its code only downloads when a book is opened
  { path: 'books/:id', loadComponent: () => import('./reader/reader.component').then((m) => m.ReaderComponent) },
];
