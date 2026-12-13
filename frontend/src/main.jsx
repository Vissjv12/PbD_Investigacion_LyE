import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import { esDemostracion, iniciarSesion } from "./api.mjs";
import { Biblioteca } from "./modules/biblioteca/Biblioteca.jsx";
import { Admin } from "./modules/admin/Admin.jsx";
import { Evaluaciones } from "./modules/checklist/Evaluaciones.jsx";
import { Tablero } from "./modules/tablero/Tablero.jsx";
import "./styles.css";

const MODULOS = [
  { clave: "biblioteca", nombre: "Biblioteca" },
  { clave: "evaluaciones", nombre: "Evaluaciones" },
  { clave: "tablero", nombre: "Tablero" },
];

function Login({ alEntrar }) {
  const [estado, cambiarEstado] = useState({ enviando: false, error: "" });

  async function enviar(evento) {
    evento.preventDefault();
    const datos = new FormData(evento.currentTarget);
    cambiarEstado({ enviando: true, error: "" });
    try {
      alEntrar(await iniciarSesion(datos.get("correo").trim(), datos.get("password")));
    } catch (error) {
      cambiarEstado({ enviando: false, error: error.message });
    }
  }

  return (
    <main className="login">
      <div className="login-intro">
        <span className="marca">PbD-ReqGuide AA/PC</span>
        <h1>Ingeniería de requisitos con Privacy by Design</h1>
        <p>Evalúa aplicaciones de verificación de edad (AA) y control parental (PC) con criterios PBD-01..PBD-07, marcos regulatorios y trazabilidad verificable.</p>
      </div>
      <form onSubmit={enviar}>
        <h2>Iniciar sesión</h2>
        {esDemostracion && <p className="ayuda">Demostración · <code>demo@example.com</code> / <code>iso-demo</code></p>}
        <label>Correo electrónico<input name="correo" type="email" autoComplete="username" required /></label>
        <label>Contraseña<input name="password" type="password" autoComplete="current-password" required /></label>
        {estado.error && <p className="error" role="alert">{estado.error}</p>}
        <button className="primario" type="submit" disabled={estado.enviando}>{estado.enviando ? "Entrando…" : "Entrar"}</button>
      </form>
    </main>
  );
}

function App() {
  const [sesion, cambiarSesion] = useState(null);
  const [vista, cambiarVista] = useState("biblioteca");
  // Organización y evaluación en las que se está trabajando; se comparten entre Evaluaciones y Tablero.
  const [foco, cambiarFoco] = useState({ organizacionId: null, evaluacionId: null });
  const [preseleccion, cambiarPreseleccion] = useState(null);
  if (!sesion) return <Login alEntrar={cambiarSesion} />;

  function salir() {
    cambiarSesion(null);
    cambiarVista("biblioteca");
    cambiarFoco({ organizacionId: null, evaluacionId: null });
    cambiarPreseleccion(null);
  }

  function abrirEvaluacionDesdeFicha({ organizacionId = null, evaluacionId = null, familiaId = null, normaId = null, aviso = "" }) {
    cambiarFoco({ organizacionId, evaluacionId });
    cambiarPreseleccion(evaluacionId ? null : { familiaId, normaId, aviso });
    cambiarVista("evaluaciones");
  }

  return (
    <>
      <header className="barra">
        <div className="barra-interior">
          <span className="marca">
            <svg className="marca-icono" width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <rect x="3" y="3" width="18" height="18" rx="3" stroke="currentColor" strokeWidth="2" />
              <path d="M8 8h8M8 12h8M8 16h5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
            </svg>
            <span>PbD-ReqGuide AA/PC</span>
          </span>
          <div className="sesion">
            <span className="sesion-usuario">{sesion.usuario.nombre}</span>
            <button type="button" onClick={salir}>Cerrar sesión</button>
          </div>
        </div>
      </header>
      <div className="modulos-barra">
        <nav className="modulos-nav" aria-label="Módulos">
          {[...MODULOS, ...(sesion.usuario.rol === "admin" ? [{ clave: "admin", nombre: "Administración" }] : [])].map(({ clave, nombre }) => (
            <button type="button" key={clave} aria-pressed={vista === clave} onClick={() => { if (clave !== "evaluaciones") cambiarPreseleccion(null); cambiarVista(clave); }}>{nombre}</button>
          ))}
        </nav>
      </div>
      {vista === "evaluaciones" && (
        <Evaluaciones
          sesion={sesion}
          foco={foco}
          preseleccion={preseleccion}
          alLimpiarPreseleccion={() => cambiarPreseleccion(null)}
          alCambiarFoco={cambiarFoco}
          alVerTablero={() => cambiarVista("tablero")}
        />
      )}
      {vista === "tablero" && (
        <Tablero
          sesion={sesion}
          foco={foco}
          alCambiarFoco={cambiarFoco}
          alAbrirLista={(evaluacionId) => { cambiarFoco({ ...foco, evaluacionId }); cambiarVista("evaluaciones"); }}
        />
      )}
      {vista === "admin" && sesion.usuario.rol === "admin" && <Admin sesion={sesion} />}
      {vista === "biblioteca" && <Biblioteca sesion={sesion} foco={foco} alAbrirEvaluacion={abrirEvaluacionDesdeFicha} />}
    </>
  );
}

createRoot(document.getElementById("root")).render(<App />);
