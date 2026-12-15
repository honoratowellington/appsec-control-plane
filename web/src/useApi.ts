import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "./api";

export type Load<T> =
  | { kind: "loading" }
  | { kind: "error"; code: string; status: number }
  | { kind: "ready"; data: T };

export function useApi<T>(path: string | null): [Load<T>, () => void] {
  const [load, setLoad] = useState<Load<T>>({ kind: "loading" });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!path) return;
    let live = true;
    setLoad({ kind: "loading" });
    api<T>("GET", path)
      .then((data) => live && setLoad({ kind: "ready", data }))
      .catch((e: unknown) => {
        if (!live) return;
        const err = e instanceof ApiError ? e : new ApiError(0, "network");
        setLoad({ kind: "error", code: err.code, status: err.status });
      });
    return () => {
      live = false;
    };
  }, [path, tick]);
  return [load, useCallback(() => setTick((t) => t + 1), [])];
}
