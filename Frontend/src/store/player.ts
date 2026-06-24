import { create } from "zustand";

interface PlayerState {
  currentTime: number;
  seek: (t: number) => void;
  setCurrentTime: (t: number) => void;
}

export const usePlayerStore = create<PlayerState>((set) => ({
  currentTime: 0,
  seek: (t) => set({ currentTime: t }),
  setCurrentTime: (t) => set({ currentTime: t }),
}));
