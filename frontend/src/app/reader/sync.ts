/**
 * Lookups in the page map the API sends: pageStarts[0] is when page 1 starts.
 * The maths that builds the map lives in backend/app/services/sync_math.py (tested with pytest),
 * so here we only ever look things up.
 */

// A page's own start time belongs to that page, even after float rounding
const TOLERANCE = 1e-6;

/** Which page is being read at this moment of the audio (whole-book seconds). */
export function pageAt(pageStarts: number[], seconds: number): number {
  let page = 1;
  for (let i = 0; i < pageStarts.length; i++) {
    if (pageStarts[i] > seconds + TOLERANCE) {
      break; // starts only go up, so no later page can match
    }
    page = i + 1;
  }
  return page;
}

/** When this page starts in the audio (whole-book seconds). */
export function startOfPage(pageStarts: number[], page: number): number {
  return pageStarts[page - 1] ?? 0;
}
