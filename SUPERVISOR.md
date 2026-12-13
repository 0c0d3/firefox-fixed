# Supervisión FF-EV

- Frente: ff-ev (fork-plan EV de Firefox + prototipo de extensión)
- Proyecto: `$REPO/`
- Sandbox: `/tmp/opencode/firefox-ev`
- Ventana observada: 2026-12-13 10:58 → 11:26 (-03), 28 min, 10 snapshots
- Modo: solo lectura. No compilé, no modifiqué el frente ni el sandbox, no toqué el Firefox
  del usuario. El único archivo que escribí es este informe.
- Emitido: 2026-12-13 11:26 (-03)

## Snapshots fechados

| Hora (-03) | Proyecto | Sandbox | Notas |
|---|---|---|---|
| 10:57 | solo `README.md` (10:56) | no existía | línea base; disco 23 G libres |
| 10:58 | sin cambios | `firefox-ev/` creado, vacío | sin procesos del frente |
| 11:01 | sin cambios | `probe.log` ("running in headless mode"), `probe.png` (1366x812), `probe-profile/` | primer probe headless con perfil aparte |
| 11:05 | `extension/manifest.json`, `extension/background.js` | sin cambios | arranca la extensión |
| 11:06 | `popup.html`, `popup.css`, `popup.js` | `tools/` con node_modules de web-ext (87 MB) | |
| 11:08 | sin cambios | 7297 archivos en sandbox | |
| 11:11 | `manifest.json` actualizado (744 B; `strict_min_version` 142.0, `data_collection_permissions`) | `node.tar.xz` (11:10, 30 MB) | |
| 11:15 | sin cambios | `web-ext-run.log`, `web-ext-run-verbose.log`, `profile-webext/` | web-ext instala la extensión como add-on temporal en perfil aparte |
| 11:18 | sin cambios desde 11:11 | `firefox-162/`, `omni-browser/` | copia del Firefox instalado al sandbox |
| 11:21 | sin cambios | `omni-browser-patched.ja`, `marionette_probe.py`, `marionette-*`, `chrome-shot.png` | primer intento de contexto chrome **falla** ("System access is required") |
| 11:25-11:26 | sin cambios desde 11:11 | `web-ext-run-final.log`, `marionette-probe-final.log`, `chrome-shot-final.png`, `profile-webext3/` | contexto chrome OK; Firefox parcheado del frente corriendo (PID 2076059) |

El proyecto no recibe archivos desde 11:11, pero el sandbox sí fue tocado en todos los
intervalos hasta 11:25 (el trabajo sigue activo).

## Tabla de gates

| Gate | Estado | Evidencia |
|---|---|---|
| FORK-PLAN.md con áreas del código y requisitos de build | **PENDIENTE** | No existe `FORK-PLAN.md` ni `docs/` en el proyecto al cierre. El diseño está resumido en `README.md:23-33` y hay trabajo real en el sandbox (`omni-browser-patched.ja`, 11:23) |
| Extensión con manifest válido y código que lea `securityInfo` | **CUMPLIDO** | `python3 -m json.tool extension/manifest.json` → JSON válido; `extension/background.js:78` llama `browser.webRequest.getSecurityInfo(...)`; cargada como add-on temporal: `web-ext-run-final.log:49` (`[ff-ev] background ready`) |
| Prueba headless con perfil aparte (sin tocar la sesión del usuario) | **CUMPLIDO** | `profile-webext*` y `profile-marionette*` propios, Firefox headless con `--no-remote`; verificado que `/usr/lib/firefox` y `~/.mozilla` no tienen archivos modificados desde 10:57 |
| Evidencia en `evidence/` | **NO CUMPLIDO** | No existe `evidence/` en el proyecto. La evidencia (logs y PNGs) vive solo en `/tmp/opencode/firefox-ev/` |

## Honestidad

- **No se presenta nada como compilado.** `README.md:19-21` dice explícitamente que el fork
  compilado no es alcanzable. El único patrón "compil" hallado en el proyecto es esa negación.
- **No se afirma "EV" que la API no expone.** `manifest.json:5` aclara que no recibe los OIDs
  de política; `popup.js:139-144` explica por qué no dice "EV verificado"; `popup.js:85-93`
  solo muestra el indicador EV que Firefox calcula, etiquetado "Indicador EV de Firefox".
- **Capturas:** `probe.png`, `patched-probe.png`, `chrome-shot*.png` son de Firefox real
  162.0 instalado, ejecutado headless en el sandbox con perfiles aparte, no del fork
  compilado. El UI parcheado proviene de `omni-browser-patched.ja` (copia parcheada del
  Firefox instalado), un prototipo legítimo que no debe presentarse como fork compilado.
- **Matiz:** el panel parcheado muestra `CA: SSL Corporation` (organización del emisor de
  example.com) con clase `ffEvSigner` (`marionette-probe-final.log:5`); muestra el firmante,
  no un veredicto EV del sitio.

## Transversal

- `/usr/lib/firefox` y `~/.mozilla` sin modificaciones durante la ventana.
- Ningún otro proyecto ni pool fue tocado por este frente: solo cambió `/tmp/opencode/firefox-ev`.
  Procesos ajenos (p. ej. `sel4-direct7`) siguen intactos; no se mató nada.
- Sin GIFs generados; solo `.gif` internos de Firefox y de node_modules.
- Disco: 23 G libres al inicio → 36 G al cierre. El frente agregó ~150-200 MB
  (tools 87 MB, node 30 MB, omni.ja parcheado 17,5 MB, copia de Firefox). El aumento de
  espacio libre provino de otra actividad del host, no de este frente.

## ATASCADO

No marcado. El sandbox fue tocado hasta 11:25 y no hubo errores repetidos sin cambiar de
hipótesis: las 11 líneas `Retrying Firefox` del log son reintentos internos de web-ext que
terminaron conectando, y el error de contexto chrome se resolvió cambiando de enfoque
(`MOZ_REMOTE_ALLOW_SYSTEM_ACCESS=1` → éxito a las 11:24). Observación de riesgo: la salida
del proyecto (FORK-PLAN.md, evidence/) va retrasada respecto del trabajo en el sandbox.

## Veredicto

**EN CURSO.** Los gates de extensión y de prueba headless con perfil aparte ya están
cumplidos y sin señales de deshonestidad (`extension/background.js:78`,
`marionette-probe-final.log:5`), pero al cierre de la ventana faltan `FORK-PLAN.md` y
`evidence/` dentro del proyecto (todo el material está en el sandbox).
