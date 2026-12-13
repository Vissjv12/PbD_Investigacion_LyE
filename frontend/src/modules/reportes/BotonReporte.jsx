import React, { useState } from "react";
import { urlApi } from "../../api.mjs";
import { obtenerReporte } from "./descarga.mjs";

// Botones de M6 (RF-09) para el tablero de M5: descarga PDF, hoja de cálculo XLSX y matriz CSV.
export function BotonReporte({ sesion, evaluacionId }) {
  const [estado, cambiarEstado] = useState({ formato: "", error: "" });
  const sinApi = !urlApi;

  async function descargar(formato) {
    cambiarEstado({ formato, error: "" });
    try {
      const { blob, nombre } = await obtenerReporte({ base: urlApi, token: sesion.access_token, evaluacionId, formato });
      const enlace = document.createElement("a");
      enlace.href = URL.createObjectURL(blob);
      enlace.download = nombre;
      document.body.append(enlace);
      enlace.click();
      enlace.remove();
      setTimeout(() => URL.revokeObjectURL(enlace.href), 1000);
      cambiarEstado({ formato: "", error: "" });
    } catch (error) {
      cambiarEstado({ formato: "", error: error.message });
    }
  }

  const ocupado = Boolean(estado.formato);

  return (
    <div className="reporte">
      <div className="acciones">
        <button type="button" className="primario" onClick={() => descargar("pdf")} disabled={sinApi || ocupado}>
          {estado.formato === "pdf" ? "Generando PDF…" : "Descargar PDF"}
        </button>
        <button type="button" onClick={() => descargar("xlsx")} disabled={sinApi || ocupado}>
          {estado.formato === "xlsx" ? "Generando Excel…" : "Exportar Excel (.xlsx)"}
        </button>
        <button type="button" onClick={() => descargar("csv")} disabled={sinApi || ocupado}>
          {estado.formato === "csv" ? "Generando CSV…" : "Matriz CSV"}
        </button>
      </div>
      {sinApi && <p className="ayuda">Disponible al conectar el backend (modo demostración).</p>}
      {estado.error && <p className="error" role="alert">{estado.error}</p>}
    </div>
  );
}
