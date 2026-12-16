import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

/** Short success confirmations after a save. Announced politely to screen readers. */
type Notify = (text: string) => void;
const Ctx = createContext<Notify>(() => {});

export const useToast = () => useContext(Ctx);

export function ToastProvider({ children, ttlMs = 5000 }: { children: ReactNode; ttlMs?: number }) {
  const { t } = useTranslation();
  const [text, setText] = useState<string | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const notify = useCallback<Notify>((value) => {
    window.clearTimeout(timer.current);
    setText(value);
    timer.current = window.setTimeout(() => setText(null), ttlMs);
  }, [ttlMs]);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  return (
    <Ctx.Provider value={notify}>
      {children}
      {/* The live region stays mounted so every new message is announced. */}
      <div className="toast-region" role="status" aria-live="polite">
        {text && (
          <div className="toast">
            <span>{text}</span>
            <button type="button" className="toast__close" aria-label={t("common.dismiss")}
              onClick={() => setText(null)}>×</button>
          </div>
        )}
      </div>
    </Ctx.Provider>
  );
}
