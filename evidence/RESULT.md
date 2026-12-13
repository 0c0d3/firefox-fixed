# RESULT — FF-EV (2026-12-13)

Entorno: Linux x86_64, Firefox **162.0**, 23 GB libres, sin
`clang`/`rustc`/`cargo`/`mach`, sin fuente de Firefox en disco. Todo se ejecutó
en `/tmp/opencode/firefox-ev` con perfiles temporales. **No se tocó el Firefox
del usuario ni `/usr/lib/firefox`.**

## Resumen

| Objetivo | Resultado | Evidencia |
|---|---|---|
| Fork compilado con identidad EV azul | **NO logrado** — sin fuente compilable en este host: `mach artifact install` exige checkout hg/git, Taskcluster da 404, sin clang/rust/mach bootstrap; espacio insuficiente | `environment.log`, `docs/FORK-PLAN.md` §5 y §11 |
| AppImage/tarball como fuente de fork | **NO** — son binarios empaquetados, no fuente | `docs/FORK-PLAN.md` §1 |
| Especificación del cambio nativo | **Logrado** | `docs/FORK-PLAN.md` |
| Fork-lite de recursos sin compilar | **Logrado y verificado**: `omni.ja` parcheado, Firefox 162 del sandbox arranca headless y muestra el firmante en azul oscuro | `fork-lite.patch`, `marionette-probe.log`, `fork-lite-chrome.png`, `fork-lite-launch.log` |
| Patch EV sobre la fuente real Firefox 164.0a1 | **Logrado**: parche JS/CSS aplicable + verificación por inyección en `omni.ja` del Firefox 162 | `patches/firefox-164-ev-identity.patch`, `ev-source-marionette.log`, `ev-source-paypal.png` |
| Extensión prototipo con `securityInfo` | **Lograda y verificada** en Firefox 162 headless | `extension-run.log`, `extension-run-2.log`, `extension-marionette.log` |
| Popup: azul **solo** con EV | **Logrado y verificado**: EV=true → `#0a2540`; false/desconocido → gris sin azul | `popup-probe.log`, `popup-ev-true.png`, `popup-ev-false.png`, `popup-ev-unknown.png` |
| Protocolos DoH/ODoH/HTTP-3 | **Parcial**: DoH-only verificado; ODoH sin endpoints públicos; HTTP/3 pref habilitado | `protocol-probe.log`, `zz-0c0d3-protocols.js`, `docs/FORK-PLAN.md` §9 |
| `web-ext lint` | **0 errores, 0 avisos** | `web-ext-lint.log` |
| VPN integrada modificable | **NO** — propietaria de Mozilla | `docs/FORK-PLAN.md` §6 |

## 1. Extensión: qué se probó realmente

`extension/` es una WebExtension Manifest V3 para Firefox
(`background.scripts`, event page; Firefox no usa service workers de
extensiones como Chrome). En `webRequest.onHeadersReceived` (solo
`main_frame` HTTPS, con `blocking`) llama a
`webRequest.getSecurityInfo(details.requestId, {certificateChain: true})`.

Prueba real: Firefox 162 headless, perfil temporal
`/tmp/opencode/firefox-ev/profile-webext4`, extensión instalada como add-on
temporal con `web-ext run` y navegación a `https://example.com` vía Marionette
después de la instalación. Registro capturado en `extension-run.log`:

```
[ff-ev] background ready
[ff-ev] {"url":"https://example.com/","capturedAt":1797172059698,"state":"secure",
"isExtendedValidation":false,"isUntrusted":null,"isDomainMismatch":null,
"isNotValidAtThisTime":null,"protocolVersion":"TLSv1.3",
"cipherSuite":"TLS_AES_128_GCM_SHA256","errorMessage":null,"chainLength":4,
"certificate":{"subject":"CN=example.com",
"issuer":"CN=Cloudflare TLS Issuing ECC CA 3,O=SSL Corporation,C=US",
"organization":null,"issuerOrganization":"SSL Corporation",
"validity":{"start":1795564114000,"end":1803340388000},
"fingerprintSha256":"56:98:69:96:43:6E:5E:FD:8E:93:55:47:9C:92:C9:7A:C3:A5:C1:D2:56:99:78:32:39:67:4C:B4:4D:0C:52:20",
"serialNumber":"77:28:85:10:DF:7E:2B:1D:5B:1E:BC:34:9A:11:DB:61"}}
```

Interpretación honesta:
- `securityInfo` funciona y entrega sujeto, emisor, validez, huella SHA-256,
  cadena y estado TLS.
- `isExtendedValidation` **sí existe** en la API de Firefox (está en
  `toolkit/components/extensions/schemas/web_request.json`), pero es un
  booleano calculado por Firefox: la extensión **no recibe los OIDs de
  política** y no puede verificar EV por sí misma. En example.com fue `false`
  (certificado DV), como se espera.
- El popup se verificó aparte con un harness de fixtures (§3), con DOM y
  capturas reales; la sesión de la extensión prueba la ruta de datos que lo
  alimenta (`storage.session` por pestaña) y el registro completo.

## 2. Fork-lite: qué se probó realmente

Sobre `firefox-162.0.tar.xz` extraído en el sandbox (334 MB):

1. `unzip browser/omni.ja`. El ZIP original tiene un prefijo de 4 bytes y el
   directorio central al inicio; `unzip` avisa y extrae igual (exit code 2).
2. Parche en `browser-siteIdentity.js` y `identity-block.css` (diff completo en
   `fork-lite.patch`): chip `#0a2540`, texto blanco, `O=` del sujeto como
   firmante o `CA: <O= del emisor>` si el sujeto no trae organización, tooltip
   con sujeto/emisor completos.
3. Repack: `zip -X -r` → 17.568.389 bytes (el original tiene 56.670.632 y una
   disposición optimizada). Se conservó `browser/omni.ja.orig`.
4. Arranque headless del **Firefox del sandbox** con perfil aparte:
   `MOZ_HEADLESS=1 ./firefox --headless --new-instance --profile <tmp> --screenshot <png> https://example.com`
   → **exit 0**, screenshot de contenido escrito (`fork-lite-launch.log`).
5. Verificación de la UI chrome por Marionette (con
   `MOZ_REMOTE_ALLOW_SYSTEM_ACCESS=1`, contexto chrome). Resultado
   (`marionette-probe.log`):

```
ui: {"className":"verifiedDomain ffEvSigner",
"labelValue":"CA: SSL Corporation",
"labelCollapsed":false,
"labelTooltip":"Sujeto: CN=example.com\nEmisor: CN=Cloudflare TLS Issuing ECC CA 3,O=SSL Corporation,C=US",
"url":"https://example.com/"}
```

Screenshot real de la ventana chrome: `fork-lite-chrome.png` (PNG 1366×768,
capturado por WebDriver en contexto chrome).

Límites: es un parche de recursos, no un fork nativo; no reclama EV; el método
de repack no está soportado por Mozilla; se pierde la optimización de arranque
del `omni.ja` original.

## 3. Popup: azul solo cuando EV

`popup.js` decide con `record.isExtendedValidation === true`:

- **true:** el bloque `.signer.ev` usa `#0a2540`, etiqueta «Institución firmante
  (EV)» y muestra el nombre de la institución (`O=` del sujeto; si falta, el
  `O=` de la CA emisora).
- **false o desconocido:** `.signer` gris (`#33383f`), **sin `#0a2540` en ningún
  elemento**, y aviso de que la API de extensiones no expone los OIDs de
  política EV.
- El resto del panel (sujeto, emisor, validez, huella, serie, TLS, cifrado,
  cadena) se mantiene igual.

Verificado headless con el Firefox del sandbox y Marionette sobre un harness con
fixtures (`popup_probe.py`, `popup-harness.html`, `popup-mock-browser.js`),
perfil temporal aparte:

```
ev=1:       signerBg "rgb(10, 37, 64)"  (=#0a2540)  signerName "Banco Ejemplo, S.A."  hasBlueAnywhere true
ev=0:       signerBg "rgb(51, 56, 63)"              hasBlueAnywhere false            aviso de OIDs
ev=unknown: signerBg "rgb(51, 56, 63)"              hasBlueAnywhere false            aviso de OIDs
```

Capturas reales: `popup-ev-true.png`, `popup-ev-false.png`,
`popup-ev-unknown.png`. La extensión actualizada se reinstaló con `web-ext` en
un perfil temporal y volvió a capturar `securityInfo` real
(`extension-run-2.log`).

## 4. Protocolos: DoH, ODoH y HTTP/3

**Nativo vs habilitado:** Firefox 162 ya implementa DoH/TRR, ODoH (sobre
Oblivious HTTP) y HTTP/3. El archivo nuevo
`defaults/pref/zz-0c0d3-protocols.js` dentro de `omni.ja` **solo cambia
defaults**; no agrega protocolos ni toca criptografía.

Valores leídos con Marionette en el Firefox del sandbox (perfil temporal,
`protocol-probe.log`):

```
mode: 3   modeDefault: 3   modeUserValue: false
uri: https://cloudflare-dns.com/dns-query
useOhttp: false   ohttpConfigUri: ""   ohttpRelayUri: ""   ohttpUri: ""
http3: true       http3Default: true
trrModeRuntime: 3 (= MODE_TRRONLY)   trrUriRuntime: https://cloudflare-dns.com/dns-query
```

- **DoH:** mode 3 (DoH only) y endpoint público real de Cloudflare. El estado en
  runtime coincide (`Services.dns.currentTrrMode` = 3). `example.com` y
  `mozilla.org` cargaron completos en un perfil limpio → resolución DoH
  funcionando.
- **ODoH:** queda **deshabilitado** (`use_ohttp=false`) porque no hay endpoints
  públicos de ODoH para DNS verificables en la distribución local. Los tres
  URIs (`config_uri`, `relay_uri`, `uri`) se dejan comentados y explicados; no
  se inventaron URLs.
- **HTTP/3:** `network.http.http3.enable=true` explícito. En esta build ya era
  el default; solo se verificó el pref, **no** la negociación H3 contra un
  servidor.

## 5. Fuente real Firefox 164.0a1: patch EV verificado por inyección

Fuente: `/tmp/opencode/firefox-src/firefox-main` (164.0a1, ~5 GB, sin `.git` ni
`.hg`). Patch: `patches/firefox-164-ev-identity.patch` (JS + CSS).

Implementación en `browser-siteIdentity.js`, rama segura de
`_refreshIdentityIcons`, condicionada a `this._isEV`. Usa la API existente:
`_secInfo = gBrowser.securityUI.secInfo` y `getIdentityData()`, que lee
`nsIX509Cert` (`organization`, `issuerOrganization`, `subjectName`,
`issuerName`). Muestra `O=` del sujeto o `CA: <O= del emisor>` y agrega
`ffEvSigner`; el CSS pinta `#0a2540` solo con esa clase.

**Build bloqueado (documentado, no intentado de nuevo):** `./mach artifact
install` → `ValueError: Must provide path to exactly one of hg and git`; el
atajo por URL de Taskcluster → 404; no hay clang/rust/cargo ni bootstrap; 23 GB
insuficientes. No hay fork compilado.

Verificación por inyección en `omni.ja` (mapeo leído del ZIP, repack con
`zip -X -r`, Firefox 162 del sandbox headless + perfil temporal + Marionette,
2 corridas de 3):

| Sitio | `_isEV` | `secInfoEV` | Clase | Label | Fondo icon-box |
|---|---|---|---|---|---|
| PayPal | `1048576` (bitmask, truthy) | `true` | `verifiedDomain ffEvSigner` | “PayPal, Inc.” | `rgb(10, 37, 64)` = `#0a2540` |
| example.com | `0` | `false` | `verifiedDomain` | vacío/colapsado | transparente |

La corrida 1 también dio EV en Bank of America, Chase, Wells Fargo y DigiCert,
todos con fondo azul y `errors: []`.

**Ajuste de layout:** la captura anterior no mostraba el chip porque
`browser.urlbar.trustPanel.featureGate=true` (default) oculta
`#identity-icon-box` con `display:none`; el azul se calculaba pero no se
pintaba. El parche final fuerza `display:flex` solo en `.ffEvSigner`, muestra
la etiqueta blanca (104×23) y oculta el trust icon solo en EV. Verificación
final empaquetada: PayPal `#identity-icon-box` 128×24 `rgb(10, 37, 64)`, 2437
px azules y 95 blancos en la captura recortada; example.com `display:none`,
0×0, trust icon 24×24 y **0 px** azules. Capturas recortadas:
`ev-final-paypal-urlbar.png`, `ev-final-paypal-identity.png`,
`ev-final-normal-urlbar.png`.

## 6. Lo que NO se logró y por qué

- **Fork compilado / build artifact:** bloqueado por la ausencia de checkout
  hg/git con revisión conocida, 404 del atajo de Taskcluster, falta de
  clang/rust/cargo/bootstrap y espacio insuficiente. Detalle en
  `docs/FORK-PLAN.md` §11.
- **AppImage de LibreWolf como fuente:** es un ELF con squashfs (binario
  empaquetado). Se puede desempaquetar con `unsquashfs`, pero no compilar.
- **Tarball de Firefox como fuente:** es una distribución binaria completa
  (`firefox-bin`, `.so`, `omni.ja`). Sirve como banco de pruebas (y así se usó),
  no para build.
- **Tratamiento EV en la extensión:** la API expone el booleano
  `isExtendedValidation` pero no los OIDs de política, así que la extensión no
  puede verificar EV.
- **ODoH extremo a extremo:** no hay endpoints públicos de target/relay
  verificables; se dejó deshabilitado para no romper DoH.
- **Negociación HTTP/3 real:** solo se verificó el pref habilitado, no el uso de
  QUIC contra un servidor.
- **VPN integrada:** propietaria de Mozilla; no se modifica ni con el fork.

## 7. Reproducción

Extensión (requiere `web-ext`; no está instalado en el sistema):

```bash
# En un entorno con web-ext y Firefox:
web-ext lint --source-dir "$REPO/extension"
web-ext run \
  --source-dir "$REPO/extension" \
  --firefox /usr/bin/firefox \
  --firefox-profile /tmp/opencode/firefox-ev/profile-webext \
  --keep-profile-changes --no-reload --start-url https://example.com
# Headless: MOZ_HEADLESS=1 web-ext run ... -v
# Para ver console.log de la extensión, en el perfil:
#   user_pref("devtools.console.stdout.content", true);
```

Instalación manual: `about:debugging#/runtime/this-firefox` → cargar
`extension/manifest.json` como complemento temporal.

Fork-lite (requiere el tarball local, `unzip` y `zip`):

```bash
mkdir -p /tmp/opencode/firefox-ev/fork && cd /tmp/opencode/firefox-ev/fork
tar -xf $DOWNLOADS/firefox-162.0.tar.xz
mkdir omni && cd omni
unzip ../firefox/browser/omni.ja          # avisa por el prefijo, extrae igual
# aplicar los cambios de evidence/fork-lite.patch sobre:
#   chrome/browser/content/browser/browser-siteIdentity.js
#   chrome/browser/skin/classic/browser/identity-block/identity-block.css
zip -X -r ../browser-patched.ja .
cp ../firefox/browser/omni.ja ../firefox/browser/omni.ja.orig
cp ../browser-patched.ja ../firefox/browser/omni.ja
MOZ_HEADLESS=1 ../firefox/firefox --headless --new-instance \
  --profile /tmp/opencode/firefox-ev/profile-patched \
  --screenshot /tmp/opencode/firefox-ev/patched.png https://example.com
```

Marionette (para leer la UI chrome):

```bash
MOZ_HEADLESS=1 MOZ_REMOTE_ALLOW_SYSTEM_ACCESS=1 \
  ./firefox --headless --new-instance --profile <tmp> --marionette
# Cliente mínimo publicado: evidence/marionette_probe.py
# (SetContext chrome, lee #identity-icon-label y captura la ventana).
```

Popup (harness con fixtures):

```bash
D=/tmp/opencode/firefox-ev/popup-repro; mkdir -p "$D"
cp "$REPO/extension/popup."* "$D/"
cp "$REPO/evidence/popup-harness.html" "$D/_harness.html"
cp "$REPO/evidence/popup-mock-browser.js" "$D/mock-browser.js"
# Ajustar BASE en popup_probe.py a "file://$D/_harness.html" y correr:
python3 "$REPO/evidence/popup_probe.py" 2828
```

Protocolos (requiere el `omni.ja` raíz repackeado con
`evidence/zz-0c0d3-protocols.js` en `defaults/pref/`):

```bash
python3 "$REPO/evidence/protocol_probe.py" 2828
```

Patch de fuente Firefox 164 (desde la raíz de la fuente):

```bash
patch -p1 < "$REPO/patches/firefox-164-ev-identity.patch"
```

Verificación por inyección (resumen; el mapeo real está en `docs/FORK-PLAN.md` §11):

```bash
unzip browser/omni.ja.orig -d omni-164
cp browser/base/content/browser-siteIdentity.js omni-164/chrome/browser/content/browser/
cp browser/themes/shared/identity-block/identity-block.css omni-164/chrome/browser/skin/classic/browser/identity-block/
cd omni-164 && zip -X -r ../browser-164-patched.ja . && cd ..
cp browser/omni.ja browser/omni.ja.orig        # backup
cp browser-164-patched.ja browser/omni.ja
MOZ_HEADLESS=1 MOZ_REMOTE_ALLOW_SYSTEM_ACCESS=1 ./firefox --headless --new-instance \
  --profile /tmp/opencode/firefox-ev/profile-evsrc --marionette
python3 "$REPO/evidence/ev_source_probe.py" 2828 /tmp/ev-shot
```

## 8. Inventario de evidencia

| Archivo | Contenido |
|---|---|
| `environment.log` | Firefox 162.0, herramientas ausentes, espacio, host. |
| `web-ext-lint.log` | Lint del manifiesto: 0 errores / 0 avisos. |
| `extension-run.log` | Log completo de `web-ext run -v` con la instalación y el registro `[ff-ev]` real. |
| `extension-marionette.log` | Cliente Marionette de la sesión de la extensión (navegó example.com). |
| `fork-lite.patch` | Diff unificado de los dos recursos parcheados de `omni.ja`. |
| `fork-lite-launch.log` | Arranque headless del Firefox parcheado (exit 0). |
| `fork-lite-content.png` | Screenshot de contenido del arranque del Firefox parcheado. |
| `marionette-probe.log` | Consulta chrome final: `ffEvSigner`, `CA: SSL Corporation`, tooltip sujeto/emisor. |
| `marionette_probe.py` | Cliente Marionette mínimo usado para la verificación (sin dependencias). |
| `fork-lite-chrome.png` | Screenshot real de la ventana chrome parcheada (1366×768). |
| `extension-run-2.log` | Prueba headless repetida con la extensión actualizada: instalación + registro `[ff-ev]` real. |
| `popup-probe.log` | DOM y color computado del popup para EV=true, false y desconocido. |
| `popup_probe.py` | Probe Marionette del popup (sin dependencias). |
| `popup-harness.html` | Harness que carga `popup.js`/`popup.css` con un `browser` mockeado. |
| `popup-mock-browser.js` | Mock mínimo de `browser.tabs`/`storage.session` con fixtures por `?ev=`. |
| `popup-ev-true.png`, `popup-ev-false.png`, `popup-ev-unknown.png` | Capturas reales del popup en los tres estados (Marionette/WebDriver). |
| `protocol-probe.log` | Prefs efectivos y de default, estado TRR en runtime y cargas HTTPS con DoH-only. |
| `protocol_probe.py` | Probe Marionette de protocolos. |
| `zz-0c0d3-protocols.js` | Archivo de prefs agregado a `defaults/pref/` de `omni.ja`. |
| `ev-source-marionette.log` | PayPal (EV) vs example.com: `_isEV`, `isExtendedValidation`, clase, label, colores y errores. |
| `ev-source-multi-sites.log` | Corrida 1: PayPal, Bank of America, Chase, Wells Fargo y DigiCert con EV y fondo azul. |
| `ev_source_probe.py` | Probe Marionette usado para la verificación de la fuente parcheada. |
| `ev-source-paypal.png`, `ev-source-normal.png` | Capturas reales chrome 1366×768: EV con azul vs sitio normal sin azul. |
| `ev-layout-diagnosis.log` | Diagnóstico del layout: `#identity-icon-box` `display:none` por el trust-panel gate, y prueba en vivo del override. |
| `ev_layout_probe.py` | Probe que midió el estado actual, aplicó el CSS candidato en vivo y capturó elementos. |
| `ev-layout-candidate-identity.png`, `ev-layout-candidate-urlbar.png` | Capturas del CSS candidato aplicado en runtime (antes de fijarlo en la fuente). |
| `ev-final-marionette.log` | Verificación final con el parche empaquetado: PayPal EV vs example.com. |
| `ev_final_probe.py` | Probe final (mediciones + capturas por elemento). |
| `ev-final-paypal-identity.png`, `ev-final-paypal-urlbar.png`, `ev-final-normal-urlbar.png` | Capturas recortadas reales: chip EV, barra EV y barra no-EV. |
| `png_analyze.py`, `png-pixel-analysis.log` | Análisis de píxeles: 2437 px `#0a2540` en EV, **0** en no-EV. |
| `SHA256SUMS` | Hashes de la evidencia, de la extensión y de los `omni.ja` parcheados. |

No hay GIF ni capturas simuladas.
