import { useSyncExternalStore } from "react";

const noop = () => () => {};

/** false during server render and hydration, true afterwards. Use it for anything that depends on the
 *  browser's locale, time zone or storage, so the first browser render matches the server HTML. */
export function useHydrated() {
  return useSyncExternalStore(
    noop,
    () => true,
    () => false,
  );
}
