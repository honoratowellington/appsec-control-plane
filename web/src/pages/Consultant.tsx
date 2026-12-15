import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import type { ConsultantCustomer } from "../api";
import { useSession } from "../session";
import { useApi } from "../useApi";
import { LoadState } from "./States";

/**
 * Consultant workspace (IAM-05): the customers whose administrators granted this consultant
 * time-boxed access. Access exists only through those grants; nothing here is a standing role.
 */
export function Consultant() {
  const { t, i18n } = useTranslation();
  const { selectOrg, reload } = useSession();
  const navigate = useNavigate();
  const [load, retry] = useApi<ConsultantCustomer[]>("/v1/consultant/customers");

  async function open(c: ConsultantCustomer) {
    await reload();
    selectOrg(c.org_id);
    navigate("/");
  }

  return (
    <>
      <header className="page-header">
        <h1>{t("consultant.title")}</h1>
        <p className="page-header__intro">{t("consultant.intro")}</p>
      </header>
      <section className="card">
        <LoadState load={load} retry={retry} />
        {load.kind === "ready" && (load.data.length === 0 ? <p className="muted">{t("consultant.empty")}</p> : (
          <div className="table-wrap" tabIndex={0} role="region" aria-label={t("consultant.title")}>
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">{t("consultant.customer")}</th>
                  <th scope="col">{t("admin.role")}</th>
                  <th scope="col">{t("consultant.expires")}</th>
                  <th scope="col"><span className="visually-hidden">{t("admin.actions")}</span></th>
                </tr>
              </thead>
              <tbody>
                {load.data.map((c) => (
                  <tr key={c.org_id}>
                    <th scope="row">{c.name}</th>
                    <td>{t(`roles.${c.role}`)}</td>
                    <td>{new Date(c.expires_at).toLocaleString(i18n.language)}</td>
                    <td className="actions">
                      <button type="button" onClick={() => void open(c)}
                        aria-label={t("consultant.openNamed", { name: c.name })}>{t("consultant.open")}</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
        <p className="muted small">{t("consultant.note")}</p>
      </section>
    </>
  );
}
