import { createContext, useCallback, useContext, useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

/**
 * Accessible confirm/prompt dialogs on the native <dialog> element (modal, focus kept inside,
 * Escape cancels, focus returns to the trigger). Replaces window.confirm/prompt/alert.
 */
interface Request {
  kind: "confirm" | "prompt" | "alert";
  title: string;
  body?: string;
  confirmLabel?: string;
  tone?: "danger" | "default";
  label?: string;
  minLength?: number;
  maxLength?: number;
}
type Answer = { ok: boolean; value: string };
interface Pending extends Request { resolve: (a: Answer) => void }

interface DialogApi {
  confirm: (r: Omit<Request, "kind">) => Promise<boolean>;
  prompt: (r: Omit<Request, "kind">) => Promise<string | null>;
  alert: (r: Omit<Request, "kind" | "tone">) => Promise<void>;
}

const Ctx = createContext<DialogApi | null>(null);

export function useDialog(): DialogApi {
  const api = useContext(Ctx);
  if (!api) throw new Error("useDialog outside DialogProvider");
  return api;
}

export function DialogProvider({ children }: { children: ReactNode }) {
  const [pending, setPending] = useState<Pending | null>(null);
  const open = useCallback((r: Request) => new Promise<Answer>((resolve) => setPending({ ...r, resolve })), []);
  const api = useRef<DialogApi>({
    confirm: async (r) => (await open({ ...r, kind: "confirm" })).ok,
    prompt: async (r) => {
      const a = await open({ ...r, kind: "prompt" });
      return a.ok ? a.value : null;
    },
    alert: async (r) => { await open({ ...r, kind: "alert" }); },
  });
  return (
    <Ctx.Provider value={api.current}>
      {children}
      {pending && <DialogView req={pending} onClose={(a) => { setPending(null); pending.resolve(a); }} />}
    </Ctx.Provider>
  );
}

function DialogView({ req, onClose }: { req: Request; onClose: (a: Answer) => void }) {
  const { t } = useTranslation();
  const ref = useRef<HTMLDialogElement>(null);
  const opener = useRef<Element | null>(null);
  const [value, setValue] = useState("");
  const id = useId();

  useEffect(() => {
    opener.current = document.activeElement;
    const d = ref.current;
    if (!d) return;
    if (typeof d.showModal === "function") d.showModal();
    else d.setAttribute("open", "");
    const first = d.querySelector<HTMLElement>("input, textarea, [data-autofocus]");
    first?.focus();
    return () => {
      if (opener.current instanceof HTMLElement && opener.current.isConnected) opener.current.focus();
    };
  }, []);

  const tooShort = req.kind === "prompt" && value.trim().length < (req.minLength ?? 1);
  function submit(e: FormEvent) {
    e.preventDefault();
    if (tooShort) return;
    onClose({ ok: true, value: value.trim() });
  }
  const cancel = () => onClose({ ok: false, value: "" });

  return (
    <dialog
      ref={ref}
      className="dialog"
      aria-labelledby={`${id}-t`}
      aria-describedby={req.body ? `${id}-b` : undefined}
      onCancel={(e) => { e.preventDefault(); cancel(); }}
    >
      <form method="dialog" onSubmit={submit}>
        <h2 id={`${id}-t`}>{req.title}</h2>
        {req.body && <p id={`${id}-b`}>{req.body}</p>}
        {req.kind === "prompt" && (
          <div className="field">
            <label htmlFor={`${id}-v`}>{req.label}</label>
            <textarea id={`${id}-v`} rows={3} value={value} maxLength={req.maxLength ?? 1000}
              onChange={(e) => setValue(e.target.value)} aria-describedby={req.minLength ? `${id}-h` : undefined} />
            {req.minLength && (
              <small id={`${id}-h`} className="muted">{t("dialog.minLength", { n: req.minLength })}</small>
            )}
          </div>
        )}
        <div className="dialog__actions">
          {req.kind !== "alert" && (
            <button type="button" onClick={cancel} data-autofocus={req.tone === "danger" ? "" : undefined}>
              {t("dialog.cancel")}
            </button>
          )}
          <button
            type="submit"
            data-autofocus={req.kind !== "prompt" && req.tone !== "danger" ? "" : undefined}
            className={req.tone === "danger" ? "button button--danger-solid" : "button button--primary"}
            disabled={tooShort}
          >
            {req.confirmLabel ?? t(req.kind === "alert" ? "dialog.ok" : "dialog.confirm")}
          </button>
        </div>
      </form>
    </dialog>
  );
}
