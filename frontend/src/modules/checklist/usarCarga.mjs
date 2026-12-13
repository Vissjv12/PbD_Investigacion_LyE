import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Carga datos con una función estable (envuélvela en useCallback). Conserva los datos anteriores mientras
 * recarga y descarta las respuestas que llegan tarde, para que una consulta vieja no pise una más nueva.
 */
export function usarCarga(cargar) {
  const [estado, cambiarEstado] = useState({ cargando: true });
  const version = useRef(0);

  const recargar = useCallback(() => {
    const mia = ++version.current;
    cambiarEstado((previo) => ({ datos: previo.datos, cargando: true }));
    return cargar().then(
      (datos) => { if (mia === version.current) cambiarEstado({ datos, cargando: false }); },
      (error) => { if (mia === version.current) cambiarEstado((previo) => ({ datos: previo.datos, error: error.message, cargando: false })); },
    );
  }, [cargar]);

  useEffect(() => {
    recargar();
    return () => { version.current++; };
  }, [recargar]);

  return { ...estado, recargar };
}
