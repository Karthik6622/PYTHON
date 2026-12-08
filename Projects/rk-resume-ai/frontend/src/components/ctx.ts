"use client";
import { createContext, useContext } from "react";

export const Ctx = createContext<{ me: any; refresh: () => Promise<void>; guard: (e: unknown) => void; notify: (t: string) => void }>({
  me: null, refresh: async () => {}, guard: () => {}, notify: () => {},
});
export const useApp = () => useContext(Ctx);
