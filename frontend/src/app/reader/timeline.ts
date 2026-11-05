/**
 * The whole-book timeline: many audio files behave as one long recording.
 * This is the ONLY place that converts between
 *   "seconds into the whole book"  and  "track number + seconds into that track".
 * Pure functions: numbers in, numbers out - no Angular, no audio element.
 */

export interface TimelineTrack {
  duration_seconds: number | null;
}

export interface TrackPosition {
  index: number;
  offset: number;
}

// A track whose duration couldn't be read counts as 0 seconds long
function lengthOf(track: TimelineTrack): number {
  return track.duration_seconds ?? 0;
}

export function totalDuration(tracks: TimelineTrack[]): number {
  return tracks.reduce((sum, track) => sum + lengthOf(track), 0);
}

/** Seconds into the whole book where each track starts, e.g. [0, 4082.6, 8192.8] */
export function trackStarts(tracks: TimelineTrack[]): number[] {
  const starts: number[] = [];
  let start = 0;
  for (const track of tracks) {
    starts.push(start);
    start += lengthOf(track);
  }
  return starts;
}

/** Track number + seconds into that track  ->  seconds into the whole book */
export function toGlobal(tracks: TimelineTrack[], index: number, offset: number): number {
  return trackStarts(tracks)[index] + offset;
}

/** Seconds into the whole book  ->  track number + seconds into that track */
export function fromGlobal(tracks: TimelineTrack[], seconds: number): TrackPosition {
  const starts = trackStarts(tracks);
  // The last track that starts at or before this moment
  let index = 0;
  for (let i = 0; i < starts.length; i++) {
    if (starts[i] <= seconds) {
      index = i;
    }
  }
  return { index, offset: Math.max(0, seconds - starts[index]) };
}

/** 4082.6 -> "1:08:03", 75 -> "1:15" */
export function formatTime(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(whole / 3600);
  const minutes = Math.floor((whole % 3600) / 60);
  const secs = String(whole % 60).padStart(2, '0');
  return hours > 0 ? `${hours}:${String(minutes).padStart(2, '0')}:${secs}` : `${minutes}:${secs}`;
}
