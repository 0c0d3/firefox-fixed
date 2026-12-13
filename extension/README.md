# FF-EV Identity Panel (prototipo WebExtension)

Extensión de desarrollo para Firefox 162 que, en `webRequest.onHeadersReceived`,
pide `webRequest.getSecurityInfo(requestId)` de cada respuesta HTTPS de nivel
superior y muestra en un popup propio (azul oscuro `#0a2540`) el sujeto, emisor,
validez y huella SHA-256 del certificado, además del estado TLS que informa
Firefox.

## Qué hace

- Escucha solo `main_frame` HTTPS (`webRequestBlocking`, necesario para
  `getSecurityInfo`).
- Muestra `O=` del sujeto como firmante; si el sujeto no trae `O=` (típico en
  certificados DV), muestra la CA emisora como firmante secundario para no
  confundirla con el dueño del sitio.
- **Solo si `isExtendedValidation === true`** (indicador calculado por
  Firefox): el bloque del firmante se pinta en azul oscuro `#0a2540` y se
  muestra la institución firmante del certificado.
- **Si es `false` o desconocido:** el bloque del firmante queda en gris neutro
  (sin azul oscuro) y aparece el aviso de que la API de extensiones no expone
  los OIDs de política EV, así que la extensión no puede verificar EV.
- Mantiene siempre visibles sujeto, emisor, validez, huella SHA-256, serie,
  TLS, cifrado y longitud de cadena.
- Guarda el último registro por pestaña en `storage.session` para el popup.

## Qué NO hace

- No afirma “EV verificado”. La API de extensiones expone el booleano
  `isExtendedValidation` pero no los OIDs de política del certificado.
- No modifica la barra de direcciones de Firefox (eso requiere el fork nativo;
  ver `../docs/FORK-PLAN.md`).
- No envía datos a ningún servidor.

## Permisos

| Permiso | Motivo |
|---|---|
| `webRequest`, `webRequestBlocking` | Leer `getSecurityInfo` dentro de `onHeadersReceived`. |
| `storage` | Guardar el último registro por pestaña para el popup. |
| `host_permissions: https://*/*` | Recibir las respuestas HTTPS. |

## Probar

Instalación temporal (no requiere firma):

1. Abrir `about:debugging#/runtime/this-firefox`.
2. “Cargar complemento temporal…” y elegir `manifest.json`.
3. Navegar a una página HTTPS y hacer clic en el icono de la extensión.

O con `web-ext` (no está instalado en el sistema; en el sandbox de esta sesión
se instaló `web-ext@9.4.0` bajo `/tmp/opencode/firefox-ev/tools`):

```bash
web-ext run \
  --source-dir "$REPO/extension" \
  --firefox /usr/bin/firefox \
  --firefox-profile /tmp/opencode/firefox-ev/profile-webext \
  --keep-profile-changes --no-reload --start-url https://example.com
```

En headless: `MOZ_HEADLESS=1 web-ext run ...`.
Para ver los `console.log` de la extensión: `web-ext run -v` (y, en el perfil,
`user_pref("devtools.console.stdout.content", true);`).

Validación de manifiesto:

```bash
web-ext lint --source-dir "$REPO/extension"
```

Resultado en esta sesión: `errors 0, notices 0, warnings 0`.

## Archivos

- `manifest.json` — Manifest V3. En Firefox se usa `background.scripts`
  (event page); Firefox no ejecuta service workers de extensiones como Chrome.
- `background.js` — lectura de `securityInfo` y log `[ff-ev]`.
- `popup.html`, `popup.css`, `popup.js` — panel azul oscuro.
