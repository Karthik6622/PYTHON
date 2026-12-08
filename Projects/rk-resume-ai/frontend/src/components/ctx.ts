"use client";
import { createContext, useContext } from "react";

export const Ctx = createContext<{
  me: any; refresh: () => Promise<void>; guard: (e: unknown) => void; notify: (t: string) => void;
  country: string; currency: string; setCountry: (c: string) => void; go: (s: string, arg?: any) => void; nav: { section: string; arg?: any };
}>({ me: null, refresh: async () => {}, guard: () => {}, notify: () => {}, country: "IN", currency: "INR", setCountry: () => {}, go: () => {}, nav: { section: "overview" } });
export const useApp = () => useContext(Ctx);
