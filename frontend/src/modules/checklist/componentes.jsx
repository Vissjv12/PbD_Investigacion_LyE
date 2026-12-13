import React from "react";
import { formatearPorcentaje, infoEstado, totalDeItems } from "./formato.mjs";

/** Estado con símbolo y texto: el color solo refuerza, nunca es lo único que lo distingue (RNF-07). */
export function Estado({ valor }) {
  const { clase, simbolo } = infoEstado(valor);
  return (
    <span className={`estado estado-${clase}`}>
      <span aria-hidden="true">{simbolo}</span> {valor}
    </span>
  );
}

export function Cifra({ etiqueta, porcentaje, estado }) {
  return (
    <div className="cifra">
      <span className="cifra-etiqueta">{etiqueta}</span>
      <strong className="cifra-valor">{formatearPorcentaje(porcentaje)}</strong>
      <Estado valor={estado} />
    </div>
  );
}

const SEGMENTOS = [
  { clave: "c", nombre: "Cumple", clase: "seg-c" },
  { clave: "p", nombre: "Parcial", clase: "seg-p" },
  { clave: "nc", nombre: "No cumple", clase: "seg-nc" },
  { clave: "na", nombre: "No aplica", clase: "seg-na" },
  { clave: "sin_responder", nombre: "Sin responder", clase: "seg-sin" },
];

/** Barra apilada de los ítems por respuesta, con la cuenta escrita al lado de cada color. */
export function BarraConteos({ conteos }) {
  const total = totalDeItems(conteos);
  const texto = SEGMENTOS.map(({ nombre, clave }) => `${nombre} ${conteos[clave]}`).join(", ");
  return (
    <div className="conteos">
      <div className="conteos-barra" role="img" aria-label={`${total} ítems: ${texto}`}>
        {total > 0 &&
          SEGMENTOS.filter(({ clave }) => conteos[clave] > 0).map(({ clave, clase }) => (
            <span key={clave} className={clase} style={{ width: `${(conteos[clave] / total) * 100}%` }} />
          ))}
      </div>
      <ul className="conteos-lista">
        {SEGMENTOS.map(({ clave, nombre, clase }) => (
          <li key={clave}>
            <span className={`punto ${clase}`} aria-hidden="true" /> {nombre}: <strong>{conteos[clave]}</strong>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function AvisoDemostracion({ titulo }) {
  return (
    <main className="modulo">
      <div className="encabezado"><h1>{titulo}</h1></div>
      <p className="vacio" role="status">
        Esta sección necesita el backend. En modo demostración no hay organizaciones ni evaluaciones. Define{" "}
        <code>VITE_API_URL</code> en <code>.env.local</code>, reinicia Vite e inicia sesión con una cuenta del backend.
      </p>
    </main>
  );
}
