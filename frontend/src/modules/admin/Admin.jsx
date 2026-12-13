import React, { useEffect, useMemo, useState } from "react";
import { administracion, biblioteca } from "../../api.mjs";

const vacio = { nombre: "", correo: "", password: "", rol: "consultor", habilitado: true };

/**
 * Administración (M7, RF-15): crea y edita usuarios con su rol (administrador, evaluador o consultor), crea y edita
 * familias de normas, importa o actualiza una ficha desde JSON o YAML y muestra los apartados e ítems de la familia
 * elegida. Los permisos los vuelve a comprobar el backend en cada operación (RNF-03).
 */
export function Admin({ sesion }) {
  const api = useMemo(() => administracion(sesion), [sesion]);
  const [usuarios, setUsuarios] = useState([]);
  const [familias, setFamilias] = useState([]);
  const [proyectos, setProyectos] = useState([]);
  const [proyectoId, setProyectoId] = useState("");
  const [miembros, setMiembros] = useState([]);
  const [usuarioAsignar, setUsuarioAsignar] = useState("");
  const [auditoria, setAuditoria] = useState([]);
  const [familia, setFamilia] = useState("");
  const [usuario, setUsuario] = useState(vacio);
  const [id, setId] = useState(null);
  const [texto, setTexto] = useState("");
  const [tipo, setTipo] = useState("application/json");
  const [normas, setNormas] = useState([]);
  const [revisionNormas, setRevisionNormas] = useState(0);
  const [fichaEditada, setFichaEditada] = useState(null);
  const [estado, setEstado] = useState({ ocupado: true, mensaje: "", error: "" });

  async function cargar() {
    const [us, fs, ps, aud] = await Promise.all([
      api.listarUsuarios(),
      biblioteca.listarFamilias(),
      api.listarProyectos(),
      api.listarAuditoria(50),
    ]);
    setUsuarios(us); setFamilias(fs); setProyectos(ps); setAuditoria(aud);
    setFamilia(anterior => fs.some(f => String(f.id) === anterior) ? anterior : String(fs[0]?.id || ""));
    setProyectoId(anterior => ps.some(p => String(p.id) === anterior) ? anterior : String(ps[0]?.id || ""));
    setRevisionNormas(anterior => anterior + 1);
  }
  useEffect(() => { let activo = true;
    Promise.all([api.listarUsuarios(), biblioteca.listarFamilias(), api.listarProyectos(), api.listarAuditoria(50)])
      .then(([us, fs, ps, aud]) => {
        if (activo) {
          setUsuarios(us); setFamilias(fs); setProyectos(ps); setAuditoria(aud);
          setFamilia(String(fs[0]?.id || ""));
          setProyectoId(String(ps[0]?.id || ""));
          setEstado({ ocupado: false, mensaje: "", error: "" });
        }
      }).catch(e => { if (activo) setEstado({ ocupado: false, mensaje: "", error: e.message }); });
    return () => { activo = false; };
  }, [api]);

  useEffect(() => {
    let activo = true; setMiembros([]);
    if (proyectoId) api.listarMiembrosProyecto(Number(proyectoId)).then(ms => { if (activo) setMiembros(ms); })
      .catch(e => { if (activo) setEstado({ ocupado: false, mensaje: "", error: e.message }); });
    return () => { activo = false; };
  }, [api, proyectoId, revisionNormas]);

  useEffect(() => {
    let activo = true; setNormas([]);
    if (familia) biblioteca.listarNormas(Number(familia)).then(ns => { if (activo) setNormas(ns); })
      .catch(e => { if (activo) setEstado({ ocupado: false, mensaje: "", error: e.message }); });
    return () => { activo = false; };
  }, [familia, revisionNormas]);
  useEffect(() => { setFichaEditada(null); setTexto(""); }, [familia]);

  async function abrirFicha(codigo) {
    const ficha = await biblioteca.obtenerNorma(Number(familia), codigo);
    setFichaEditada(ficha); setTexto(JSON.stringify(ficha, null, 2)); setTipo("application/json");
  }

  function retirar(codigo, apartado, item) {
    if (window.confirm("¿Eliminar el contenido seleccionado? Se rechazará si tiene evaluaciones o invalida la ficha."))
      ejecutar(async () => { await api.eliminarContenido(familia, codigo, apartado, item); setFichaEditada(null); setTexto(""); }, "Contenido eliminado.");
  }

  async function ejecutar(accion, mensaje) {
    setEstado({ ocupado: true, mensaje: "", error: "" });
    try { await accion(); await cargar(); setEstado({ ocupado: false, mensaje, error: "" }); }
    catch (e) { setEstado({ ocupado: false, mensaje: "", error: e.message }); }
  }
  async function guardar(e) {
    e.preventDefault(); const datos = { ...usuario };
    delete datos.id;
    if (id && !datos.password) delete datos.password;
    await ejecutar(async () => { await api.guardarUsuario(datos, id); setUsuario(vacio); setId(null); }, "Usuario guardado.");
  }
  async function crearFamilia(e) {
    e.preventDefault(); const form = e.currentTarget; const datos = Object.fromEntries(new FormData(form));
    await ejecutar(async () => { const nueva = await api.crearFamilia(datos); setFamilia(String(nueva.id)); form.reset(); }, "Familia creada; puede importar sus fichas.");
  }
  const campo = (nombre, valor) => setUsuario(actual => ({ ...actual, [nombre]: valor }));
  return <main className="modulo admin-modulo">
    <div className="encabezado"><h1>Administración</h1></div>
    <p className="introduccion-modulo">Gestiona cuentas y publica fichas de normas. Las importaciones conservan las versiones anteriores.</p>
    {estado.error && <p role="alert" className="error">{estado.error}</p>}
    {estado.mensaje && <p className="exito" role="status">{estado.mensaje}</p>}
    <fieldset className="tarjeta" disabled={estado.ocupado}>
      <legend>Usuarios</legend>
      <form onSubmit={guardar} className="formulario admin-form">
        <h2>{id ? "Editar usuario" : "Crear usuario"}</h2>
        <div className="campos">
          <label>Nombre<input required value={usuario.nombre} onChange={e => campo("nombre", e.target.value)} /></label>
          <label>Correo<input required type="email" value={usuario.correo} onChange={e => campo("correo", e.target.value)} /></label>
          <label>Contraseña {id && "(vacía para conservarla)"}<input type="password" autoComplete="new-password" minLength={8} required={!id} value={usuario.password} onChange={e => campo("password", e.target.value)} /></label>
          <label>Rol<select aria-label="Rol" value={usuario.rol} onChange={e => campo("rol", e.target.value)}><option value="admin">Administrador</option><option value="evaluador">Evaluador</option><option value="consultor">Consultor</option></select></label>
        </div>
        <label className="admin-casilla"><input type="checkbox" checked={usuario.habilitado} onChange={e => campo("habilitado", e.target.checked)} /> Cuenta habilitada</label>
        <div className="acciones">
          <button className="primario" type="submit">Guardar usuario</button>
          {id && <button type="button" onClick={() => { setId(null); setUsuario(vacio); }}>Cancelar edición</button>}
        </div>
      </form>
      <ul className="admin-lista">{usuarios.map(u => <li key={u.id} className="admin-fila"><span>{u.nombre} · {u.correo} · {u.rol} · {u.habilitado ? "Habilitado" : "Deshabilitado"}</span>
        <div className="acciones">
          <button type="button" onClick={() => { setId(u.id); setUsuario({ ...u, password: "" }); }}>Editar {u.nombre}</button>
          {u.id !== sesion.usuario.id && u.habilitado && <button type="button" className="peligro" onClick={() => {
            if (window.confirm(`¿Deshabilitar el acceso de ${u.nombre}?`)) ejecutar(() => api.deshabilitarUsuario(u.id), "Acceso deshabilitado; se conserva el historial.");
          }}>Deshabilitar {u.nombre}</button>}
        </div>
      </li>)}</ul>
    </fieldset>
    <fieldset className="tarjeta" disabled={estado.ocupado}><legend>Familias y fichas</legend>
      {familia && <form key={`${familia}-${familias.find(f => String(f.id) === familia)?.nombre}`} className="formulario admin-form" onSubmit={e => {
        e.preventDefault(); const datos = Object.fromEntries(new FormData(e.currentTarget));
        ejecutar(async () => { await api.editarFamilia(familia, datos); setFichaEditada(null); setTexto(""); }, "Familia actualizada; historial conservado.");
      }}><h2>Editar familia seleccionada</h2>
        <div className="campos">
          <label>Nuevo nombre<input name="nombre" required defaultValue={familias.find(f => String(f.id) === familia)?.nombre} /></label>
          <label>Nueva descripción<input name="descripcion" defaultValue={familias.find(f => String(f.id) === familia)?.descripcion} /></label>
        </div>
        <div className="acciones">
          <button className="primario" type="submit">Guardar familia</button>
          <button className="peligro" type="button" onClick={() => { if (window.confirm("¿Eliminar familia y todo su contenido no evaluado?")) ejecutar(() => api.eliminarFamilia(familia), "Familia eliminada."); }}>Eliminar familia</button>
        </div>
      </form>}
      <form onSubmit={crearFamilia} className="formulario admin-form"><h2>Crear familia</h2>
        <div className="campos">
          <label>Nombre de familia<input name="nombre" required /></label>
          <label>Descripción<input name="descripcion" /></label>
        </div>
        <button className="primario" type="submit">Crear familia</button>
      </form>
      <form className="formulario admin-form" onSubmit={e => { e.preventDefault(); ejecutar(() => api.importar(familia, texto, tipo), "Ficha publicada. Puedes consultarla en Biblioteca."); }}>
        <h2>Importar o actualizar una ficha</h2>
        <div className="campos">
          <label>Familia<select aria-label="Familia" required value={familia} onChange={e => setFamilia(e.target.value)}><option value="">Seleccione una familia</option>{familias.map(f => <option key={f.id} value={f.id}>{f.nombre}</option>)}</select></label>
          <label>Formato<select aria-label="Formato" value={tipo} onChange={e => setTipo(e.target.value)}><option value="application/json">JSON</option><option value="application/yaml">YAML</option></select></label>
        </div>
        <label>Ficha<textarea aria-label="Ficha" rows={12} required value={texto} onChange={e => setTexto(e.target.value)} spellCheck={false} /></label>
        <p>La ficha debe cumplir el esquema v1.0/v2.0 e incluir al menos cinco ítems. Su familia debe coincidir con la seleccionada.</p>
        <button className="primario" type="submit">Validar y publicar ficha</button>
      </form>
      <h2>Contenido de la familia seleccionada</h2>
      <ul className="admin-lista">{normas.map(n => <li key={n.codigo} className="admin-fila"><span>{n.codigo} · {n.titulo_resumido}</span>
        <div className="acciones">
          <button type="button" onClick={() => ejecutar(() => abrirFicha(n.codigo), "Ficha cargada en el editor; modifica y publica una versión.")}>Editar {n.codigo}</button>
          <button type="button" className="peligro" onClick={() => retirar(n.codigo)}>Eliminar {n.codigo}</button>
        </div>
      </li>)}</ul>
      {fichaEditada && <section><h3>Apartados e ítems de {fichaEditada.codigo}</h3>
        <p>Para editarlos, cambia la ficha del editor y publica una nueva versión.</p>
        {fichaEditada.apartados.map(a => <div key={a.codigo}><strong>{a.codigo} · {a.nombre}</strong>
          <button type="button" className="peligro" onClick={() => retirar(fichaEditada.codigo, a.codigo)}>Eliminar apartado {a.codigo}</button>
          <ul className="admin-lista">{a.items.map(i => <li className="admin-fila" key={i.codigo}><span>{i.codigo} · {i.enunciado}</span><button type="button" className="peligro" onClick={() => retirar(fichaEditada.codigo, a.codigo, i.codigo)}>Eliminar ítem {i.codigo}</button></li>)}</ul>
        </div>)}
      </section>}
    </fieldset>
    <fieldset className="tarjeta" disabled={estado.ocupado}><legend>Permisos por proyecto (RNF-02)</legend>
      <p className="ayuda">Asigna evaluadores y consultores a cada proyecto AA/PC (mínimo privilegio). Los administradores tienen acceso total.</p>
      {proyectos.length === 0 ? <p className="ayuda">Aún no hay proyectos registrados.</p> : (
        <>
          <div className="campos">
            <label>Proyecto AA/PC
              <select value={proyectoId} onChange={e => setProyectoId(e.target.value)}>
                {proyectos.map(p => <option key={p.id} value={p.id}>{p.nombre} ({p.tipo_sistema || "Mixto"})</option>)}
              </select>
            </label>
            <label>Usuario a asignar
              <select value={usuarioAsignar} onChange={e => setUsuarioAsignar(e.target.value)}>
                <option value="">Selecciona un usuario</option>
                {usuarios.filter(u => u.rol !== "admin" && u.habilitado).map(u => (
                  <option key={u.id} value={u.id}>{u.nombre} ({u.rol})</option>
                ))}
              </select>
            </label>
          </div>
          <div className="acciones">
            <button type="button" className="primario" disabled={!proyectoId || !usuarioAsignar} onClick={() => ejecutar(async () => {
              await api.agregarMiembroProyecto(Number(proyectoId), Number(usuarioAsignar));
              setUsuarioAsignar("");
            }, "Usuario asignado al proyecto.")}>Asignar acceso</button>
          </div>
          <ul className="admin-lista">
            {miembros.length === 0 && <li className="ayuda">Sin miembros no-admin asignados a este proyecto.</li>}
            {miembros.map(m => (
              <li key={m.usuario_id} className="admin-fila">
                <span>{m.nombre} · {m.correo} · {m.rol}</span>
                <button type="button" className="peligro" onClick={() => ejecutar(() => api.quitarMiembroProyecto(Number(proyectoId), m.usuario_id), "Acceso revocado.")}>Revocar</button>
              </li>
            ))}
          </ul>
        </>
      )}
    </fieldset>
    <fieldset className="tarjeta" disabled={estado.ocupado}><legend>Auditoría y retención (PBD-07 / RNF-04 / RNF-05)</legend>
      <div className="acciones">
        <button type="button" onClick={() => ejecutar(async () => {
          const res = await api.purgarRetencion();
          setEstado(prev => ({ ...prev, mensaje: `Purga ejecutada: ${res.evidencias_purgadas} evidencias vencidas eliminadas.` }));
        }, "Política de retención ejecutada.")}>Purgar evidencias vencidas</button>
      </div>
      <div className="tabla-contenedor">
        <table className="tabla">
          <thead><tr><th>Fecha UTC</th><th>Usuario</th><th>Acción</th><th>Entidad</th><th>Detalle</th></tr></thead>
          <tbody>
            {auditoria.map(ev => (
              <tr key={ev.id}>
                <td>{ev.fecha_utc}</td><td>{ev.usuario_correo}</td><td>{ev.accion}</td><td>{ev.entidad}{ev.entidad_id ? ` #${ev.entidad_id}` : ""}</td><td>{ev.detalle}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </fieldset>
  </main>;
}
