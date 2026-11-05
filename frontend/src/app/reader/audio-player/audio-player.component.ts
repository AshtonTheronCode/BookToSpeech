import { AfterViewInit, Component, ElementRef, computed, input, output, signal, viewChild } from '@angular/core';

import { TrackRead } from '../../services/api.service';
import { formatTime, fromGlobal, toGlobal, totalDuration } from '../timeline';

/**
 * Plays many audio files as one book. Positions going in and out are always
 * whole-book seconds; timeline.ts does the conversion to "which file, how far in".
 */
@Component({
  selector: 'app-audio-player',
  templateUrl: './audio-player.component.html',
  styleUrl: './audio-player.component.scss',
})
export class AudioPlayerComponent implements AfterViewInit {
  tracks = input.required<TrackRead[]>();
  /** Whole-book seconds to resume from */
  startAt = input(0);

  /** Every position change - playback, skips and seeks, forwards or backwards */
  positionChange = output<number>();
  /** The last file played to the end */
  finished = output<void>();

  private audio = viewChild.required<ElementRef<HTMLAudioElement>>('audio');

  readonly speeds = [0.75, 1, 1.25, 1.5, 1.75, 2];
  readonly formatTime = formatTime;

  trackIndex = signal(0);
  position = signal(0);
  playing = signal(false);
  speed = signal(1);
  /** While the seek bar is being dragged, show that value instead of the playing position */
  scrubbing = signal<number | null>(null);

  total = computed(() => totalDuration(this.tracks()));
  shownPosition = computed(() => this.scrubbing() ?? this.position());

  // Switching files is asynchronous: remember where to go once the new file has loaded
  private loading = false;
  private pendingOffset = 0;
  private playAfterLoad = false;

  ngAfterViewInit(): void {
    this.seekTo(this.startAt());
  }

  togglePlay(): void {
    const audio = this.audio().nativeElement;
    if (audio.paused) {
      void audio.play();
    } else {
      audio.pause();
    }
  }

  skip(seconds: number): void {
    this.seekTo(this.position() + seconds);
  }

  seekTo(seconds: number): void {
    const target = Math.min(Math.max(0, seconds), this.total());
    const { index, offset } = fromGlobal(this.tracks(), target);
    const audio = this.audio().nativeElement;
    // While a file loads the element reports "paused", so keep the earlier play wish
    const keepPlaying = this.loading ? this.playAfterLoad : !audio.paused;
    if (index !== this.trackIndex() || !audio.src) {
      this.loadTrack(index, offset, keepPlaying);
    } else if (this.loading) {
      this.pendingOffset = offset; // same file, still loading: just change the target
    } else {
      audio.currentTime = offset;
    }
    this.setPosition(target);
  }

  onLoadedMetadata(): void {
    const audio = this.audio().nativeElement;
    audio.currentTime = this.pendingOffset;
    audio.playbackRate = this.speed(); // a new file starts at normal speed again
    this.loading = false;
    if (this.playAfterLoad) {
      void audio.play();
    }
  }

  onTimeUpdate(): void {
    if (this.loading) {
      return; // the old file's time means nothing while the new one loads
    }
    const offset = this.audio().nativeElement.currentTime;
    this.setPosition(toGlobal(this.tracks(), this.trackIndex(), offset));
  }

  onEnded(): void {
    const next = this.trackIndex() + 1;
    if (next < this.tracks().length) {
      this.loadTrack(next, 0, true); // carry straight on into the next file
    } else {
      this.setPosition(this.total());
      this.finished.emit();
    }
  }

  onScrub(event: Event): void {
    this.scrubbing.set(Number((event.target as HTMLInputElement).value));
  }

  onScrubEnd(event: Event): void {
    this.scrubbing.set(null);
    this.seekTo(Number((event.target as HTMLInputElement).value));
  }

  setSpeed(event: Event): void {
    const speed = Number((event.target as HTMLSelectElement).value);
    this.speed.set(speed);
    this.audio().nativeElement.playbackRate = speed;
  }

  private loadTrack(index: number, offset: number, play: boolean): void {
    this.loading = true;
    this.pendingOffset = offset;
    this.playAfterLoad = play;
    this.trackIndex.set(index);
    this.audio().nativeElement.src = this.tracks()[index].audio_url;
  }

  private setPosition(seconds: number): void {
    this.position.set(seconds);
    this.positionChange.emit(seconds);
  }
}
