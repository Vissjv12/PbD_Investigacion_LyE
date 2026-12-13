import React from "react";
import { Bar, BarChart, CartesianGrid, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { infoEstado } from "../checklist/formato.mjs";

const COLORES_ESTADO = {
  "no-iniciado": "#5d6b80",
  "en-inicio": "#a63a2a",
  "en-progreso": "#a36a00",
  "casi-conforme": "#1f6f78",
  "conforme": "#1d6b37",
  "no-aplica": "#7c889b",
};
const AZUL = "#174d8b";

export const colorDe = (estado) => (estado ? COLORES_ESTADO[infoEstado(estado).clase] : AZUL);

/**
 * Gráfico de barras con su equivalente en texto: cada barra lleva su valor escrito y debajo hay una tabla con los
 * mismos datos, para que el gráfico no sea la única forma de leer el resultado (RNF-07).
 * `datos`: { barra (0-100), etiqueta, estado? } más la clave de `categoria`. Un porcentaje nulo se dibuja en 0 y
 * se rotula «—».
 */
export function GraficoBarras({ titulo, descripcion, datos, categoria, encabezadoCategoria, horizontal = true, alElegir }) {
  const alto = horizontal ? Math.max(120, datos.length * 44 + 40) : 260;
  const filas = datos.map((dato) => ({ ...dato, fill: colorDe(dato.estado) }));
  return (
    <figure className="grafico">
      <figcaption>
        <strong>{titulo}</strong>
        {descripcion && <span>{descripcion}</span>}
      </figcaption>
      <div className="grafico-lienzo" role="img" aria-label={`${titulo}. ${datos.map((d) => `${d[categoria]}: ${d.etiqueta}`).join("; ")}`}>
        <ResponsiveContainer width="100%" height={alto}>
          <BarChart
            data={filas}
            layout={horizontal ? "vertical" : "horizontal"}
            margin={{ top: 18, right: horizontal ? 64 : 16, bottom: 4, left: horizontal ? 8 : 0 }}
            barCategoryGap="22%"
          >
            <CartesianGrid strokeDasharray="3 3" horizontal={!horizontal} vertical={horizontal} />
            {horizontal ? (
              <>
                <XAxis type="number" domain={[0, 100]} tickFormatter={(valor) => `${valor} %`} />
                <YAxis type="category" dataKey={categoria} width={112} tick={{ fontSize: 13 }} />
              </>
            ) : (
              <>
                <XAxis type="category" dataKey={categoria} tick={{ fontSize: 13 }} />
                <YAxis type="number" domain={[0, 100]} tickFormatter={(valor) => `${valor} %`} width={52} />
              </>
            )}
            <Tooltip formatter={(_valor, _nombre, { payload }) => [payload.etiqueta, "Cumplimiento"]} cursor={{ fill: "#e6eef9" }} />
            <Bar
              dataKey="barra"
              isAnimationActive={false}
              cursor={alElegir ? "pointer" : "default"}
              onClick={alElegir ? (dato) => alElegir(dato.payload ?? dato) : undefined}
            >
              <LabelList dataKey="etiqueta" position={horizontal ? "right" : "top"} style={{ fontSize: 13, fontWeight: 600, fill: "#172743" }} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <details className="grafico-datos">
        <summary>Ver los datos del gráfico en una tabla</summary>
        <table className="tabla">
          <thead>
            <tr>
              <th scope="col">{encabezadoCategoria}</th>
              <th scope="col">Cumplimiento</th>
              {datos.some((d) => d.estado) && <th scope="col">Estado</th>}
            </tr>
          </thead>
          <tbody>
            {datos.map((dato, posicion) => (
              <tr key={`${dato[categoria]}-${posicion}`}>
                <th scope="row">{dato[categoria]}</th>
                <td>{dato.etiqueta}</td>
                {datos.some((d) => d.estado) && <td>{dato.estado}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
