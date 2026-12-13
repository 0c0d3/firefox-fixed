# FORK-PLAN — Identidad EV en azul oscuro para Firefox 162

**Estado:** especificación técnica y pruebas de recursos. **No** es un fork
compilado: en este host no hay código fuente de Firefox ni toolchain de
compilación. Lo que sí se probó está marcado como **[VERIFICADO]** con evidencia
en `../evidence/`.

Fecha de la verificación: 2026-12-13. Host: Linux x86_64, Firefox 162.0,
23 GB libres, sin `clang`/`rustc`/`cargo`/`mach`.

> Las rutas de código se verificaron contra el espejo público de
> mozilla-central (`github.com/mozilla/gecko-dev`, rama `master`) en la fecha
> indicada. Para el tag exacto de Firefox 162 hay que re-verificarlas: master
> puede haber cambiado. Las que no se pudieron verificar se marcan
> **«a localizar en mozilla-central»** y no se inventan.
>
> Además, este documento se amplió con la **fuente real de Firefox 164.0a1**
> disponible en este host (`/tmp/opencode/firefox-src/firefox-main`): ver §11
> para el parche EV sobre la fuente y el bloqueo exacto de compilación.

---

## 0. Resumen ejecutivo

| Objetivo | Estado en este entorno |
|---|---|
| Fork compilado de Firefox con identidad EV azul | **No alcanzable**: sin fuente ni toolchain; espacio insuficiente. |
| Especificación del cambio nativo | **Entregada** en este documento. |
| Fork-lite de recursos (sin compilar) | **[VERIFICADO]**: `omni.ja` parcheado, Firefox 162 del sandbox arranca headless y muestra `CA: SSL Corporation` en el bloque de identidad. |
| Extensión prototipo mostrando certificado/firmante | **[VERIFICADO]** en Firefox 162 headless: `securityInfo` real capturado (TLS 1.3, sujeto, emisor, validez, SHA-256, flag EV de Firefox). |
| VPN integrada | **Propietaria de Mozilla**: no se modifica ni con el fork. |

---

## 1. Fuente vs. binario: qué permite cada artefacto

| Artefacto | Qué es | ¿Sirve para compilar el fork? | ¿Sirve para probar? |
|---|---|---|---|
| `mozilla-central` (checkout) | Código fuente C++/Rust/JS/CSS | **Sí** (con toolchain) | Sí |
| `firefox-162.0.tar.xz` | Distribución **binaria**: `firefox-bin`, librerías `.so`, `omni.ja` | **No**: no contiene fuentes ni objetos de compilación | **Sí**: es un runtime completo; `omni.ja` se puede desempaquetar y repackear |
| `librewolf-162.0-1-linux-x86_64-appimage.AppImage` | ELF con squashfs: un runtime binario empaquetado (LibreWolf es un downstream de Firefox) | **No**: es un paquete, no un árbol de build | Sí, con `unsquashfs` (disponible); mismo tipo de parche de recursos |
| Firefox instalado (162.0) | Binario del sistema | No | Sí, para la extensión |

**Por qué el AppImage y el tarball no permiten un fork compilado:** ambos son
la *salida* de un build ajeno. Contienen código máquina, librerías y recursos
empaquetados (`omni.ja`, squashfs), pero no los fuentes ni los objetos
intermedios que `mach` necesita. Con ellos se puede hacer un **fork-lite de
recursos** (parchear JS/CSS/HTML dentro de `omni.ja`, como se hizo acá), pero no
cambiar código nativo (C++/Rust), ni regenerar binarios, ni firmar una
distribución. El AppImage además requiere desempaquetar squashfs y no incluye
la cadena de herramientas de Mozilla.

**Conclusión:** para un fork real hace falta un checkout de mozilla-central y
un entorno de build. El tarball/AppImage son banco de pruebas, no fuente.

---

## 2. Dónde vive hoy la identidad/seguridad de la barra

**[VERIFICADO] contra mozilla-central master** (contenido de archivos):

| Área / ruta | Qué contiene |
|---|---|
| `browser/base/content/navigator-toolbox.inc.xhtml` | Markup del `#identity-box`, `#identity-icon`, `#identity-icon-label`, permisos y notificaciones. |
| `browser/base/content/browser-siteIdentity.js` | `gIdentityHandler`: `_isEV` (mira `STATE_IDENTITY_EV_TOPLEVEL`), `getIdentityData()` (`cert.organization`, `cert.issuerOrganization \|\| cert.issuerCommonName`), actualización del icono/label y sección EV del popup de identidad. |
| `browser/themes/shared/identity-block/identity-block.css` | Estilos del bloque de identidad (el tema del urlbar). |
| `browser/components/urlbar/UrlbarInput.sys.mjs` | Entrada de la barra. En este archivo no se encontraron referencias EV (búsqueda de `EV`, `ExtendedValidation`, `validEV`, `EVPolicy`, `policyOID`). No prueba que no exista en otros archivos del urlbar. |
| `security/certverifier/CertVerifier.h` | Núcleo de la decisión EV: `enum class EVStatus : uint8_t { NotEV = 0, EV = 1 }`, parámetro de salida `evOidPolicy`, `FLAG_MUST_BE_EV`, y el comentario `*evOidPolicy == SEC_OID_UNKNOWN means the cert is NOT EV`. |
| `security/manager/ssl/SSLServerCertVerification.cpp` | Consume `aEVStatus` (telemetría Glean `ev_status`: 0 fallo, 1 DV, 2 EV) tras la verificación TLS. |
| `security/manager/ssl/nsNSSCertificate.cpp` | Comentario en `Write`: «This field used to be the cached EV status, but it is no longer necessary.» |
| `security/manager/pki/` | **[VERIFICADO]** solo diálogos/recursos (`nsNSSDialogHelper`, `nsNSSDialogs`, `pippki.sys.mjs`, `resources`); ya no es donde se decide EV. |
| `toolkit/components/extensions/schemas/web_request.json` | La API de extensiones sí define `SecurityInfo.isExtendedValidation` (además de `certificates`, `state`, `isUntrusted`, `isDomainMismatch`, etc.). |

**Flujo conceptual (los tramos intermedios exactos hay que localizarlos):**

```
cadena X.509
  → verificación TLS (mozilla::pkix + confianza NSS)
  → CertVerifier devuelve EVStatus (EV/NotEV) + evOidPolicy
  → [a localizar] propagación por nsITransportSecurityInfo / SecurityUI
  → docshell marca STATE_IDENTITY_EV_TOPLEVEL
  → gIdentityHandler (_isEV) actualiza el bloque de identidad
  → DOM (navigator-toolbox.inc.xhtml) + CSS (identity-block.css)
```

Los archivos exactos de la propagación (IDL de `nsITransportSecurityInfo`,
`CommonSocketControl`, docshell, IPC de contenido) están **a localizar en
mozilla-central**; no se afirman rutas no verificadas.

**Qué se quitó y qué quedó:** la UI de la barra ya no da un tratamiento visual
distintivo a EV, pero el verificador sigue calculando `EVStatus` y
`browser-siteIdentity.js` conserva ramas EV (popup, `_isEV`). Es decir: el fork
no necesita reimplementar criptografía; necesita **volver a surfacear** un
estado que el motor todavía calcula. (No se cita un número de bug porque no se
verificó.)

---

## 3. Tratamiento EV: OIDs de política y organización del sujeto

### 3.1 Detección

- Un certificado EV se reconoce por la extensión X.509 *Certificate Policies*
  y por la política EV de la CA emisora. Firefox ya tiene esta lógica en
  `CertVerifier` (`EVStatus`, `evOidPolicy`), con `FLAG_MUST_BE_EV` para exigir
  EV sin fallback a DV.
- El OID de las *EV Guidelines* del CA/Browser Forum es `2.23.140.1.1`, pero
  las CA usan además OIDs propios. **No hardcodear una lista inventada**: usar
  la metadata de CA/NSS y el resultado de `CertVerifier`.
- Un certificado DV no es EV aunque el sitio sea HTTPS. Un certificado que
  dice EV pero cuya cadena falla (no confiable, expirado, dominio incorrecto)
  debe tratarse como **inválido**, nunca como EV.

### 3.2 Datos a mostrar

- **Institución firmante:** `O=` del sujeto del certificado hoja
  (`cert.organization`, ya usado por `getIdentityData()`).
- **CA emisora:** `O=` del emisor (`cert.issuerOrganization`), mostrada
  explícitamente como CA (nunca como dueño del sitio).
- **Nombre completo:** sujeto y emisor completos en tooltip/panel, no truncados
  en el único lugar visible.
- El OID de política (`evOidPolicy`) solo si se propaga; es dato técnico,
  mostrarlo en el panel de detalles, no en la barra.

### 3.3 Límite de la extensión

La WebExtension recibe `isExtendedValidation` (booleano calculado por Firefox)
y los campos del certificado, pero **no recibe los OIDs de política**. Por eso
el prototipo muestra el booleano como «indicador EV de Firefox» con una nota, y
nunca afirma por sí mismo que un sitio sea EV.

---

## 4. Diseño de presentación en azul oscuro

### 4.1 Paleta y contraste

Fondo base `#0a2540`, superficie elevada `#103253`, texto `#ffffff`, texto
secundario `#b9c9dd`, acento `#8fc2ff`, éxito `#7ee2b8`, aviso `#ffd27a`,
error `#ffb4a9`.

Ratios calculados (WCAG 2.x, script reproducible):

| Combinación | Contraste |
|---|---|
| `#ffffff` sobre `#0a2540` | **15.54:1** |
| `#b9c9dd` sobre `#0a2540` | **9.22:1** |
| `#8fc2ff` sobre `#0a2540` | **8.38:1** |
| `#7ee2b8` sobre `#0a2540` | **9.96:1** |
| `#ffd27a` sobre `#0a2540` | **10.91:1** |
| `#ffb4a9` sobre `#0a2540` | **9.14:1** |
| `#ffffff` sobre `#103253` | **13.10:1** |
| `#b9c9dd` sobre `#103253` | **7.77:1** |

Todos superan AAA (7:1) para texto normal; el mínimo interno es 7.77:1.

### 4.2 Estados

| Estado | Condición | Presentación |
|---|---|---|
| **EV válido** | `EVStatus::EV`, cadena confiable, dominio correcto, dentro de validez | Fondo `#0a2540`, texto blanco, escudo + «Institución verificada: {O=}», tooltip con sujeto/emisor/OID. |
| **DV** | `EVStatus::NotEV`, cadena válida | **Sin** azul EV: candado estándar del tema. El panel puede decir «Conexión segura (DV)». El azul se reserva para EV. |
| **Inválido** | no confiable / expirado / dominio no coincide | Rojo de error, icono de advertencia + motivo textual. Nunca EV. |
| **EV con error** | `EVStatus::EV` pero cadena inválida | Se degrada a **Inválido**. |
| **Débil / mixto** | cifrado débil o contenido mixto | Amarillo de aviso con motivo. |

Regla de oro: **no usar solo color** para distinguir estados (icono + texto),
y no mostrar el chip azul si el certificado no es válido.

### 4.3 Accesibilidad

- Contraste mínimo 7:1 (ver tabla); foco visible con `#8fc2ff` (8.38:1).
- Estados con texto e icono, no solo color.
- `aria-label` en el bloque de identidad y en el botón del panel; el popup con
  `lang="es"` y `aria-live="polite"`.
- No truncar la información crítica: el chip se recorta con `…` pero el
  tooltip/panel muestra el DN completo.
- Respetar `prefers-reduced-motion` y `prefers-contrast`.
- Tamaño de texto ≥ 12 px en la barra, ≥ 13 px en el panel; no depender de
  hover para datos essenciales.

### 4.4 Features a «rollear» y a dejar intactas

**Rollback (solo presentación EV):**
- Chip/etiqueta EV en el bloque de identidad y su CSS.
- Sección EV del popup de identidad (organización del certificado).
- (Opcional) tooltip con OID de política.

**Dejar intactas:**
- Verificación de cadena, `EVStatus`, OCSP/CRL, Certificate Transparency.
- HSTS, HTTPS-Only, DoH, Safe Browsing, permisos, cookies, tracking protection.
- Manejo de errores de certificado y excepciones.
- **VPN integrada**: propietaria, no se toca (ver §6).

---

## 5. Requisitos de build y verificación

### 5.1 Toolchain

Un build de Firefox en Linux x86_64 requiere, según la documentación oficial
del proyecto (verificarla al iniciar):

- `clang` + `lld` (compilador/enlazador que fija mozilla-central).
- `rustc` + `cargo` (versión fijada por el repo; `mach bootstrap` los instala).
- Python 3.10+ (la versión exacta la fija el repo), `node` para tests,
  `mach`, `git`/`hg`.
- Dependencias del sistema (GTK3, X11/Wayland, `libdbus`, `pulseaudio`,
  `nasm`, etc.). `./mach bootstrap` suele pedir instalar paquetes del sistema
  con **sudo/apt** → **bloqueante en este host** (sin sudo).

Recursos: se recomienda 64-bit Linux, 4+ núcleos, 8 GB RAM mínimo (16 GB
recomendado) y **~100 GB libres** para checkout + objeto de build release
(este host tiene 23 GB). Los números exactos dependen de la configuración; son
estimaciones de planificación, no mediciones de este host.

### 5.2 Comandos

```bash
# 1. Fuente (espejo oficial Git o hg)
git clone https://github.com/mozilla-firefox/firefox
cd firefox

# 2. Toolchain (requiere red; puede pedir sudo para paquetes del sistema)
./mach bootstrap

# 3. Configuración
cat > .mozconfig <<'EOF'
ac_add_options --enable-application=browser
ac_add_options --with-branding=browser/branding/<fork-branding>
ac_add_options --enable-optimize
# mk_add_options MOZ_OBJDIR=/ruta/con/espacio/obj-fork
EOF

# 4. Build y ejecución
./mach build
./mach run
# Incremental solo de recursos de chrome:
./mach build faster
# Paquete
./mach package
```

Branding: crear `browser/branding/<fork-branding>` (nombre, iconos, `configure.sh`)
y no distribuir con la marca «Firefox» sin permiso de Mozilla.

### 5.3 Verificación del cambio

- Tests unitarios del mapeo de estados (EV/DV/inválido) con `xpcshell`.
- Test de UI chrome con un certificado de prueba EV (CA local con OID de
  política EV reconocido por NSS) usando el framework de mochitests.
- Manual: sitio con certificado EV real (banco) → chip azul con `O=` del
  sujeto; sitio DV → sin chip azul; sitio con certificado inválido → estado de
  error, nunca azul.
- Regresión: correr la suite de identidad y urlbar (`./mach test` sobre los
  directorios que se toquen; la ruta exacta de los tests está a localizar).
- Accesibilidad: contraste medido, navegación por teclado, lector de pantalla.

---

## 6. Limitación: VPN integrada propietaria

La VPN integrada de Firefox es código **propietario de Mozilla Corporation**.
No está en el árbol abierto y no se puede modificar, recompilar ni forkear
aunque se compile Firefox desde la fuente. En un fork solo se puede:

- deshabilitar/ocultar su entrada de UI, o
- reemplazarla por otro cliente VPN (de otro proveedor), sin reutilizar su
  código.

La ruta concreta (`browser/components/vpn` u otra) está **a localizar en
mozilla-central** y puede no existir en el árbol abierto. Este plan no toca la
VPN del usuario.

---

## 7. Lo que sí se puede hacer sin compilar: fork-lite de recursos

**[VERIFICADO]** con `firefox-162.0.tar.xz` extraído en
`/tmp/opencode/firefox-ev/firefox-162`:

1. `tar -xf firefox-162.0.tar.xz` (distribución binaria completa, 334 MB).
2. `unzip browser/omni.ja` en un directorio de trabajo.
   - Nota: el `omni.ja` original no es un ZIP común: tiene un prefijo de 4 bytes
     y el directorio central al principio (`PK\x01\x02` en el offset 4). `unzip`
     lo extrae avisando «extra bytes at beginning» (exit code 2).
3. Parchear:
   - `chrome/browser/content/browser/browser-siteIdentity.js`
     (rama segura de `_refreshIdentityIcons`): setear el label con `O=` del
     sujeto o `CA: <O= del emisor>`, tooltip con sujeto/emisor completos, clase
     `ffEvSigner`.
   - `chrome/browser/skin/classic/browser/identity-block/identity-block.css`:
     chip `#0a2540`, texto blanco, máximo 32ch con ellipsis.
4. Repackear: `cd omni-browser && zip -X -r ../omni-browser-patched.ja .`
   (ZIP normal con deflate; se pierde la optimización de arranque del
   `omni.ja` original, pero Firefox lo carga).
5. Backup `browser/omni.ja.orig` y copiar el parcheado como `browser/omni.ja`.
6. Probar en headless con perfil aparte:

```bash
MOZ_HEADLESS=1 ./firefox --headless --new-instance \
  --profile /tmp/opencode/firefox-ev/profile-patched \
  --screenshot /tmp/opencode/firefox-ev/patched-probe.png https://example.com
```

7. Verificación de la UI chrome vía Marionette (sin ver al usuario):
   `MOZ_REMOTE_ALLOW_SYSTEM_ACCESS=1 ./firefox --marionette --profile <tmp>`,
   `Marionette:SetContext {chrome}`, leer
   `document.getElementById("identity-icon-label").value`.

**Resultado real:** el 2026-12-13, con `https://example.com`, el bloque de
identidad devolvió:

```
className: "verifiedDomain ffEvSigner"
labelValue: "CA: SSL Corporation"
labelTooltip: "Sujeto: CN=example.com
Emisor: CN=Cloudflare TLS Issuing ECC CA 3,O=SSL Corporation,C=US"
```

y se guardó un screenshot real de la ventana chrome
(`evidence/fork-lite-chrome.png`). El Firefox del usuario no se tocó: todo se
ejecutó desde la copia del sandbox con perfil en `/tmp`.

**Límites honestos del fork-lite:**
- Es solo presentación de recursos; no cambia código nativo ni de verificación.
- No acredita EV: muestra el certificado y el firmante que Firefox ya validó.
- El método de repack no es soportado por Mozilla; una actualización lo
  sobrescribe y no hay firma de distribución.
- La optimización de arranque de `omni.ja` se pierde (arranque algo más lento).
- No sirve para producir un instalador ni un producto distribuible.

---

## 8. Plan por fases (cuando haya entorno de build)

1. **Fase 0:** checkout de fuente + `mach bootstrap` (requiere red y quizá sudo).
2. **Fase 1:** localizar la propagación `CertVerifier → nsITransportSecurityInfo → SecurityUI`;
   exponer `evOidPolicy` y `EVStatus` sin tocar la verificación.
3. **Fase 2:** parche mínimo de UI en `browser-siteIdentity.js` + `identity-block.css`
   (chip azul solo para EV válido, estados DV/inválido diferenciados).
4. **Fase 3:** accesibilidad y tests (unitarios + chrome + manual con sitio EV real).
5. **Fase 4:** branding propio, empaquetado y verificación de que la VPN
   propietaria queda fuera del alcance.

## 9. Protocolos: DoH, ODoH y HTTP/3 (fork-lite)

**Marco honesto:** Firefox 162 **ya implementa** estos protocolos. Acá no se agrega
ni se reimplementa nada: solo se cambian *defaults* de preferencias dentro de
`omni.ja` y se verifica que el binario las lea. Los nombres de pref se
confirmaron como strings reales del runtime local (`libxul.so` + `omni.ja`).

### 9.1 Qué es nativo en Firefox 162

| Protocolo | Prefs reales en el binario | Estado |
|---|---|---|
| DoH / TRR | `network.trr.mode`, `.uri`, `.bootstrap`, `.confirmationNS`, etc. | Implementación completa. |
| ODoH (Oblivious DoH sobre Oblivious HTTP) | `network.trr.use_ohttp`, `network.trr.ohttp.config_uri`, `.relay_uri`, `.uri` | Implementación presente. Los prefs existen; los endpoints por defecto están vacíos. |
| HTTP/3 sobre QUIC | `network.http.http3.*` (incluido `network.http.http3.enable`) | Implementación completa; en esta build `enable` **ya es `true` por defecto**. |

### 9.2 Qué se habilita/configure (archivo nuevo)

`defaults/pref/zz-0c0d3-protocols.js` dentro de `omni.ja` (copia en
`evidence/zz-0c0d3-protocols.js`):

- **DoH:** `network.trr.mode = 3` (DoH only) y
  `network.trr.uri = https://cloudflare-dns.com/dns-query` (endpoint público real
  de Cloudflare, elegido explícitamente).
- **ODoH:** `network.trr.use_ohttp = false`; `config_uri`, `relay_uri` y `uri`
  quedan vacíos y comentados. **Motivo:** la distribución local no documenta
  endpoints públicos de ODoH para DNS y no se inventan URLs. Los servicios
  OHTTP propios de Mozilla que aparecen en `omni.ja` (Merino, DAP) no son
  resolvers DoH y no sirven para esto. Para habilitar ODoH: llenar los tres URIs
  con endpoints verificados y poner `use_ohttp = true`.
- **HTTP/3:** `network.http.http3.enable = true` (explícito, aunque ya era el
  default). No se tocan cifrados ni algoritmos.

### 9.3 Verificación real **[VERIFICADO]**

Se repackeó el `omni.ja` raíz con `zip -X -r` (backup `omni.ja.orig`) y se
arrancó el Firefox del sandbox headless con perfil temporal y Marionette
(`evidence/protocol-probe.log`). Valores leídos desde `Services.prefs`:

```
mode: 3            modeDefault: 3     modeUserValue: false
uri: https://cloudflare-dns.com/dns-query
uriDefault: https://cloudflare-dns.com/dns-query
useOhttp: false    ohttpConfigUri: ""  ohttpRelayUri: ""  ohttpUri: ""
http3: true        http3Default: true
trrModeRuntime: 3  (= Ci.nsIDNSService.MODE_TRRONLY)
trrUriRuntime: https://cloudflare-dns.com/dns-query
```

Que `modeDefault` sea 3 y no haya user value demuestra que el valor sale del
archivo nuevo en `omni.ja`, no de una preferencia de usuario. El estado en
runtime coincide: `Services.dns.currentTrrMode` es 3 (TRR only) y
`currentTrrURI` es Cloudflare; son los mismos valores que muestra
`about:networking#dns` (código local `aboutNetworking.js`). Con DoH-only se
navegaron dos sitios (perfil limpio, sin caché): `https://example.com/` y
`https://mozilla.org/` cargaron completos, así que la resolución DoH funciona en
este host.

### 9.4 Qué queda pendiente

- ODoH extremo a extremo: requiere un target y un relay públicos (no hay).
- Medir la negociación HTTP/3 real contra un servidor; solo se verificó el pref.
- Si una red bloquea el endpoint DoH, `mode 3` rompe la resolución: usar
  `mode 2` (fallback) o cambiar `network.trr.uri`. En este host no hizo falta.
- Un fork que quiera ODoH por defecto necesitaría operar su propio relay/target
  o acordar con un proveedor: eso ya no es un cambio de recursos.

---

## 10. Riesgos y preguntas abiertas

- Las rutas exactas del tag 162 pueden diferir de master.
- Dónde se propaga `evOidPolicy` hoy: **a localizar**.
- Disponibilidad de un certificado EV de prueba para tests.
- La VPN propietaria no se puede modificar; decidir si se oculta o se deja.
- Mantener el fork con actualizaciones de seguridad de Mozilla.
- No presentar el fork-lite de recursos como un fork de producto.

---

## 11. Fuente real Firefox 164.0a1: parche EV y bloqueo de build

### 11.1 Fuente disponible

- `/tmp/opencode/firefox-src/firefox-main`: **Firefox 164.0a1**, ~5 GB, fuente
  real (C++, Rust, JS, CSS), **sin `.git` ni `.hg`**.
- Permite leer y parchear código; no alcanza para compilar en este host.

### 11.2 Bloqueo de compilación (exacto)

- `./mach artifact install` falla con
  `ValueError: Must provide path to exactly one of hg and git`: el árbol no
  tiene un checkout VCS con revisión conocida.
- El atajo por URL de Taskcluster devuelve **404**.
- No hay `clang`, `rustc`, `cargo` ni un `mach bootstrap` ejecutable (y
  bootstrap suele requerir sudo para paquetes del sistema; acá no hay sudo).
- Espacio: 23 GB libres, insuficientes para checkout + objeto de build.

**Conclusión:** no se puede instalar el build artifact ni compilar. No hay fork
compilado; lo que sigue es un parche de fuente verificado por inyección.

### 11.3 Parche implementado en la fuente

Archivo: `patches/firefox-164-ev-identity.patch` (aplicable con
`patch -p1` desde la raíz de la fuente).

- `browser/base/content/browser-siteIdentity.js`, rama segura de
  `_refreshIdentityIcons`:
  - condicionado a `this._isEV`;
  - reutiliza la API existente: `this._secInfo = gBrowser.securityUI.secInfo`
    (`nsITransportSecurityInfo`) y `getIdentityData(cert =
    this._secInfo.serverCert)`, que lee `nsIX509Cert` (`organization`,
    `issuerOrganization`, `issuerCommonName`, `subjectName`, `issuerName`);
  - muestra `O=` del sujeto o, si falta, `CA: <O= del emisor>`;
  - agrega la clase `ffEvSigner` y un tooltip con sujeto/emisor completos.
  - No se inventaron APIs nuevas.
- `browser/themes/shared/identity-block/identity-block.css`: reglas
  `#identity-box.ffEvSigner` con `#0a2540`, texto blanco y truncado accesible.
  Sin `ffEvSigner` no hay azul.

### 11.4 Verificación sin compilar (inyección en `omni.ja`)

1. Mapeo verificado leyendo el ZIP de `browser/omni.ja`:
   - `browser/base/content/browser-siteIdentity.js`
     → `chrome/browser/content/browser/browser-siteIdentity.js`
   - `browser/themes/shared/identity-block/identity-block.css`
     → `chrome/browser/skin/classic/browser/identity-block/identity-block.css`
2. Compatibilidad de versiones: el JS de la fuente 164 es **byte-idéntico** al
   JS empaquetado en el Firefox 162 del tarball (`diff` vacío); el CSS difiere
   solo en comentarios y un `:where()` del icono de tracking. Aun así, el
   runtime de prueba es 162, no 164.
3. Se desempaquetó el `omni.ja` original, se reemplazaron ambos archivos, se
   repackeó con `zip -X -r` y se arrancó el Firefox del sandbox headless con
   perfil temporal + Marionette (2 corridas de un máximo de 3).

Resultados (`evidence/ev-source-marionette.log`,
`evidence/ev-source-multi-sites.log`):

| Sitio | `_isEV` | `secInfo.isExtendedValidation` | Clase | Label | Fondo `#identity-icon-box` |
|---|---|---|---|---|---|
| PayPal | `1048576` (bitmask, truthy) | `true` | `verifiedDomain ffEvSigner` | “PayPal, Inc.” | `rgb(10, 37, 64)` = `#0a2540` |
| example.com | `0` | `false` | `verifiedDomain` | vacío, colapsado | transparente |

**Hallazgo de layout (iteración posterior):** la captura de ventana completa no
mostraba el chip porque `browser.urlbar.trustPanel.featureGate` es `true` por
defecto y la regla `@media -moz-pref(...)` de `identity-block.css` oculta
`#identity-icon-box` (`display:none`, 0×0). El fondo `#0a2540` se calculaba
pero no se pintaba: la PNG no tenía ni un píxel azul. El parche final:

- fuerza `display:flex` solo con
  `#identity-box.ffEvSigner[pageproxystate="valid"] > #identity-icon-box`;
- hace visible `#identity-icon-label` (blanco, `max-width:26ch`, ellipsis);
- oculta `#trust-icon-container` solo en EV para no duplicar el candado.

Verificación final con el parche empaquetado (PayPal EV):
`#identity-icon-box` 128×24, `rgb(10, 37, 64)`, etiqueta 104×23 blanca, trust
icon `display:none`; la captura recortada tiene 2437 px `#0a2540` y 95 px
blancos. example.com: `display:none`, 0×0, candado normal 24×24 y **0 px**
azules.

Capturas reales recortadas (WebDriver, por elemento):
`evidence/ev-final-paypal-urlbar.png`, `ev-final-paypal-identity.png`,
`ev-final-normal-urlbar.png`.

### 11.5 Límites honestos

- **No es un fork compilado**: es el parche de fuente verificado inyectándolo
  en el `omni.ja` de un Firefox 162 ya compilado.
- La fuente parcheada es 164.0a1; el runtime de prueba es 162.0.
- Solo se cambian recursos JS/CSS, no código nativo ni la verificación TLS.
- El método de repack no está soportado por Mozilla y no produce un producto
  distribuible.
