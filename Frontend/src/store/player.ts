import { create } from "zustand";

interface PlayerState {
  currentTime: number;
  playing: boolean;
  seek: (t: number) => void;
  setCurrentTime: (t: number) => void;
  setPlaying: (b: boolean) => void;
  togglePlay: () => void;
}

export const usePlayerStore = create<PlayerState>((set) => ({
  currentTime: 0,
  playing: false,
  seek: (t) => set({ currentTime: t }),
  setCurrentTime: (t) => set({ currentTime: t }),
  setPlaying: (b) => set({ playing: b }),
  togglePlay: () => set((s) => ({ playing: !s.playing })),
}));
