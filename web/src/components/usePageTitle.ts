import { useEffect } from "react";

export const APP_NAME = "AppSec Control Plane";

/** "<page h1> · AppSec Control Plane": the tab, history and screen readers name each page (WCAG 2.4.2).
 * Follows the first h1 as pages load, so a system's own name appears once it arrives. */
export function usePageTitle(): void {
  useEffect(() => {
    let last = "";
    const sync = () => {
      const h1 = document.querySelector("h1")?.textContent?.trim() ?? "";
      const title = h1 && h1 !== APP_NAME ? `${h1} · ${APP_NAME}` : APP_NAME;
      if (title !== last) document.title = last = title;
    };
    sync();
    const observer = new MutationObserver(sync);
    observer.observe(document.body, { childList: true, subtree: true, characterData: true });
    return () => observer.disconnect();
  }, []);
}
