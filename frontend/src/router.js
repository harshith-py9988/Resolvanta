"use client";

import { usePathname as useNextPathname } from "next/navigation";

let _routerPush = null;

export function registerNextRouter(pushFn) {
  _routerPush = pushFn;
}

export function navigate(to) {
  if (typeof window === "undefined") return;
  if (window.location.pathname === to) return;
  if (_routerPush) {
    _routerPush(to);
  } else {
    window.location.assign(to);
  }
  window.scrollTo({ top: 0, behavior: "auto" });
}

export function usePathname() {
  return useNextPathname() || "/";
}
