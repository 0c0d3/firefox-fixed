# DoQ en Firefox (Track R) - DNS over QUIC, diseño e implementación en borrador

Fecha: 2026-12-13. Fuente real de Firefox en disco:
`/tmp/opencode/firefox-src/firefox-main` (mozilla-central, **164.0a1**).
Entorno: Linux x86_64, **29 GB libres**, sin `clang`/`rustc`/`cargo`/`mach`.
No se tocó el Firefox del usuario ni `/usr/lib/firefox`.

> **Resumen honesto.** Firefox **no implementa DoQ** hoy. Este documento
> describe el protocolo (RFC 9250), el endpoint público de AdGuard, el mapa
> exacto del código TRR/QUIC de Firefox, y una arquitectura concreta para
> implementarlo. Hay un **patch en borrador** (`patches/doq-draft.patch`) que
> integra DoQ en TRR, agrega el framing DNS/RFC 9250 y una capa Rust sobre
> `neqo-transport`. **El patch no se compiló** (no hay toolchain en este host) y
> **el handshake DoQ no se pudo probar** (no hay cliente QUIC con ALPN `doq`).
> Lo que sí se verificó: el endpoint de AdGuard resuelve, y UDP/853 responde
> QUIC (Version Negotiation). Ver §3 y §10.

---

## 1. Estado del trabajo

| Objetivo | Estado | Evidencia |
|---|---|---|
| Documentar el endpoint DoQ de AdGuard y RFC 9250 | **Hecho** | `evidence/doq-adguard-providers.txt`, `evidence/doq-rfc9250-excerpt.txt` |
| Verificar resolución del hostname | **Hecho** | `evidence/doq-adguard-resolution.log` |
| Verificar reachability UDP/853 | **Parcial**: el puerto responde QUIC (Version Negotiation), no se probó ALPN `doq` | `evidence/doq-udp-probe.log`, `probe_doq_udp.py` |
| Handshake DoQ completo | **No verificable acá**: no hay cliente QUIC con ALPN `doq`; OpenSSL 3.0 no tiene QUIC; curl sin HTTP/3; sin aioquic | `evidence/doq-tooling.log` |
| Mapa del código Firefox (TRR, neqo, prefs) | **Hecho** | `evidence/doq-source-read.log` |
| Patch en borrador | **Hecho, sin compilar** | `patches/doq-draft.patch`, `evidence/doq-patch-check.log` |
| Compilar Firefox con DoQ | **Bloqueado**: sin clang/Rust/mach bootstrap y con 29 GB libres | §9 |

---

## 2. DoQ según RFC 9250 (hechos del RFC)

RFC 9250, "DNS over Dedicated QUIC Connections" (mayo 2022, Standards
Track). Extracto local con las secciones citadas:
`evidence/doq-rfc9250-excerpt.txt`.

| Requisito | Sección | Detalle |
|---|---|---|
| ALPN | §4.1, §8.1 | Token **`doq`** (`0x64 0x6F 0x71`) en el handshake TLS 1.3 de QUIC |
| Puerto | §4.1.1, §8.2 | **UDP/853** por defecto (MUST). Prohibido UDP/53. 443 puede acordarse como alternativa |
| Framing | §4.2 | Cada mensaje DNS va precedido por **2 octetos big-endian de longitud** (igual que DNS sobre TCP, RFC 1035 §4.2.2) |
| Streams | §4.2 | Una query por **stream bidireccional iniciado por el cliente** (0, 4, 8...). El cliente manda la query y **FIN**. El servidor responde en el mismo stream y **FIN** al terminar |
| Message ID | §4.2.1 | **MUST ser 0** en DoQ; la correlación la da el stream |
| Errores de aplicación | §4.3 | `DOQ_NO_ERROR` 0x0, `DOQ_INTERNAL_ERROR` 0x1, `DOQ_PROTOCOL_ERROR` 0x2, `DOQ_REQUEST_CANCELLED` 0x3, `DOQ_EXCESSIVE_LOAD` 0x4, `DOQ_UNSPECIFIED_ERROR` 0x5, `DOQ_ERROR_RESERVED` 0xd098ea5e |
| Cancelación | §4.3.1 | El cliente usa **STOP_SENDING** con `DOQ_REQUEST_CANCELLED` |
| Tamaño máximo | §4.6 | 65535 bytes por mensaje (el campo de longitud es de 2 octetos) |
| Reuso de conexión | §5.5.1 | SHOULD reusar una conexión persistente para múltiples queries en paralelo |
| 0-RTT | §4.5, §5.5.3 | Solo queries replayable (OPCODE QUERY/NOTIFY); riesgos de privacidad |
| Padding | §5.4 | MUST proteger contra análisis de tráfico: padding EDNS(0) (RFC 7830/8467) o padding a nivel QUIC |
| Autenticación | §5.1 | Perfil estricto como DoT/DoH: el cliente autentica al servidor por su nombre |
| Fallback | §5.2 | Si DoQ falla, el cliente puede caer a DoT y luego a DNS claro |

En el wire, entonces, **DoQ no es HTTP**: es DNS crudo (con prefijo de
longitud) sobre streams QUIC, con ALPN propio y puerto propio.

---

## 3. Endpoint DoQ de AdGuard

AdGuard publica (https://adguard-dns.io/kb/general/dns-providers/):

| Perfil | DoH | DoT | **DoQ** | DNS claro |
|---|---|---|---|---|
| Default | `https://dns.adguard-dns.com/dns-query` | `tls://dns.adguard-dns.com` | **`quic://dns.adguard-dns.com`** | 94.140.14.14, 94.140.15.15 |
| Family | `https://family.adguard-dns.com/dns-query` | `tls://family.adguard-dns.com` | **`quic://family.adguard-dns.com`** | 94.140.14.15, 94.140.15.16 |
| Unfiltered | `https://unfiltered.adguard-dns.com/dns-query` | `tls://unfiltered.adguard-dns.com` | **`quic://unfiltered.adguard-dns.com`** | 94.140.14.140, 94.140.14.141 |

La documentación de AdGuard **no escribe puerto**; por RFC 9250 §4.1.1 el
puerto por defecto es **UDP/853**. Requisitos: ALPN `doq`, SNI
`dns.adguard-dns.com`, certificado válido para ese nombre, framing de 2
octetos y Message ID 0.

### 3.1 Lo verificado desde este host

Resolución (`getent`, sin conexión):

```
94.140.15.15 / 94.140.14.14          (IPv4)
2a10:50c0::ad2:ff / 2a10:50c0::ad1:ff (IPv6)
```

Reachability UDP/853: se envió **un** datagrama QUIC de 1200 bytes con
versión no soportada (`0x0a0a0a0a`). Un servidor QUIC puede contestar con
**Version Negotiation** (RFC 9000 §5.2.2) sin establecer estado. AdGuard
contestó desde `94.140.15.15:853`:

```
Version Negotiation packet, offered versions: ['00000001', '2aca2a6a', '6b3343cf']
  -> QUIC v1 (0x00000001), QUIC v2 (0x6b3343cf) y una versión GREASE (0x2aca2a6a)
```

**Qué prueba:** hay un endpoint QUIC escuchando en UDP/853 en
`dns.adguard-dns.com`, y soporta QUIC v1 (el que usa RFC 9250).
**Qué no prueba:** que el ALPN negociado sea `doq`, ni el certificado, ni que
ese endpoint sirva DNS. Eso requiere completar el handshake, y no hay cliente
QUIC con ALPN `doq` en este host (§10).

Como contraste, mismo hostname y mismo puerto 853 pero TCP (DoT) y HTTPS
(DoH) sí se pudieron usar completos:

```
dig +tls @dns.adguard-dns.com example.com A
  -> SERVER: 94.140.14.14#853(dns.adguard-dns.com) (TLS), NOERROR, 2 respuestas A

dig +https @dns.adguard-dns.com example.com A
  -> SERVER: 94.140.15.15#443(dns.adguard-dns.com) (HTTPS), NOERROR, 2 respuestas A
```

Se consumieron exactamente **3** intentos de conexión al endpoint (UDP/853,
TCP/853, TCP/443), dentro del presupuesto.

---

## 4. DoQ vs DoT vs DoH (y DoH sobre HTTP/3)

| | DoT | DoH | DoH3 | **DoQ** |
|---|---|---|---|---|
| Transporte | TLS sobre TCP | HTTP/2 sobre TCP (o H3) | HTTP/3 sobre QUIC | **QUIC directo** |
| Puerto por defecto | 853/tcp | 443/tcp | 443/udp | **853/udp** |
| ALPN | `dot` (habitual) | `h2` | `h3` | **`doq`** |
| Mensaje DNS | 2 octetos de longitud + mensaje | cuerpo HTTP `application/dns-message` (POST) o `?dns=` base64url (GET) | igual que DoH | **2 octetos de longitud + mensaje** |
| Correlación | Message ID + orden TCP | request/response HTTP | stream HTTP | **stream QUIC bidi (ID=0)** |
| FIN tras la query | n/a (media-close) | n/a | n/a | **sí, el cliente cierra su lado del stream** |

**DoH3 no es DoQ.** Firefox ya habla DoH sobre HTTP/3 (mismas prefs
`network.trr.*`, `network.trr.force_http3_first` en
`modules/libpref/init/StaticPrefList.yaml:17710`): es HTTP/3 (ALPN `h3`,
`neqo-http3`) con una request HTTP que transporta el mensaje DNS. DoQ es
ALPN `doq` y `neqo-transport` crudo, sin HTTP. En una captura se distinguen
por puerto, ALPN del ClientHello y por la forma del stream (HTTP/3 tiene
frames HTTP; DoQ tiene longitud DNS + mensaje).

---

## 5. Firefox hoy: mapa del código TRR y del stack QUIC

No hay ninguna implementación de DoQ. La única mención en `netwerk/` es un
comentario que ya anticipa el caso (`netwerk/socket/nsISocketProvider.idl:143`,
`USED_PRIVATE_DNS`):

> If set, indicates that the connection used a privacy-preserving DNS
> transport such as DoH, DoQ or similar. Currently this field is set only
> when DoH is used via the TRR.

### 5.1 Ciclo de vida de una request TRR (DoH)

Todo está en `netwerk/dns/TRR.cpp`:

| Paso | Lugar |
|---|---|
| `TRR::Run()` -> `SendHTTPRequest()` | `TRR.cpp:134`, `TRR.cpp:215` |
| Codifica el mensaje DNS (`DNSPacket::EncodeRequest`) | `TRR.cpp:238`; `DNSPacket.cpp:397` |
| Crea la URI (`https://...`) | `TRR.cpp:154` (`CreateQueryURI`) |
| Crea `nsIChannel` (o canal OHTTP) y `AsyncOpen(this)` | `TRR.cpp:298`, `TRR.cpp:398` |
| Respuesta: `OnDataAvailable` -> `DNSPacket::OnDataAvailable` | `TRR.cpp:963`; `DNSPacket.cpp:340` |
| Fin: `OnStopRequest` -> status HTTP 200 -> `On200Response` | `TRR.cpp:894`, `TRR.cpp:775`, `TRR.cpp:941` |
| Decodifica y entrega al resolver (`ReturnData`, `FollowCname`) | `TRR.cpp:592`, `TRR.cpp:702` |
| Cancelación / timeout | `TRR.cpp:982`, `TRR.cpp:116` |

La URI TRR debe ser `https://` hoy: `TRRServiceBase::ProcessURITemplate`
trunca cualquier otro esquema (`netwerk/dns/TRRServiceBase.cpp:41-56`).

### 5.2 Prefs

51 prefs `network.trr.*` en `modules/libpref/init/StaticPrefList.yaml`
(desde `network.trr.mode` en la línea 16776). Los modos son los de
`nsIDNSService::ResolverMode` (`netwerk/dns/nsIDNSService.idl:48`):
0 off, 2 TRR-first, 3 TRR-only, 5 off explícito. El transporte DoH/ODoH/DoH3
se elige dentro de TRR, no con un modo nuevo.

### 5.3 Stack QUIC

- `neqo` está vendoreado: `third_party/rust/neqo-transport` (**v0.37.0**),
  `neqo-http3`, `neqo-qpack`, `neqo-udp`, `neqo-common`.
- El glue C++/Rust es `netwerk/socket/neqo_glue`, y **solo acepta ALPN `h3`**
  (`netwerk/socket/neqo_glue/src/lib.rs:535-537`); además envuelve
  `neqo_http3::Http3Client`, no `neqo_transport::Connection`.
- `Http3Session` maneja el socket UDP (`nsIUDPSocket`), el timer QUIC y el
  ciclo de eventos (`netwerk/protocol/http/Http3Session.cpp:185`,
  `HttpConnectionUDP.cpp:400`). Es el modelo de I/O a imitar, no el lugar
  donde meter DoQ.
- API cruda disponible en el crate vendoreado:
  `Connection::new_client(...)` (`third_party/rust/neqo-transport/src/connection/mod.rs:366`),
  `process_input` (:1139), `process_output` (:1248), `stream_send` (:4028),
  `stream_close_send` (:4094), `stream_recv` (:4134), `stream_stop_sending`
  (:4141), `authenticated` (:935), `close` (:3132), y los eventos
  `ConnectionEvent` (`third_party/rust/neqo-transport/src/events.rs:30`).

### 5.4 DNS packet

`DNSPacket` ya cumple una parte de RFC 9250:

- **Message ID 0**: `DNSPacket::EncodeRequest` escribe dos bytes `\0`
  (`netwerk/dns/DNSPacket.cpp:400-402`), que es exactamente lo que exige
  §4.2.1.
- **Falta el framing**: `OnDataAvailable` lee el mensaje crudo, sin el prefijo
  de 2 octetos (`DNSPacket.cpp:340-355`).
- **Límite 3200 bytes** (`DNSPacket.h:44`), menor que los 65535 de §4.6.
  Para resolución stub alcanza, pero no para AXFR/IXFR.

---

## 6. Arquitectura propuesta

### 6.1 Capas

```
 nsHostResolver / TRRQuery        (sin cambios)
        |
      TRR  (netwerk/dns/TRR.cpp)  (ciclo de vida, DNSPacket, cache, blocklist)
        |
   SendHTTPRequest()  ----> DoH: nsIChannel -> TRRServiceChannel -> HTTP/2 | HTTP/3 (neqo-http3)
        |
        +------------> DoQ: DoQTransaction (nuevo, netwerk/dns/)
                               |
                               +-- nsIUDPSocket (asyncListen en el hilo de TRR)
                               +-- nsITimer (timer QUIC)
                               +-- resolve del hostname (nsIDNSService nativo, sin TRR)
                               +-- DoQFraming (prefijo de 2 octetos)
                               |
                          NeqoDoQConn  (nuevo FFI Rust en netwerk/socket/neqo_glue)
                               |
                          neqo_transport::Connection  (ALPN "doq", QUIC v1)
```

### 6.2 Decisiones de diseño

- **D1 - DoQ es un transporte de TRR, no un protocolo HTTP.** Se engancha en
  `TRR::SendHTTPRequest` (renombrado conceptualmente a *send request*), antes
  de crear el canal. No pasa por `TRRServiceChannel` ni por `Http3Session`.
- **D2 - Se reutiliza `DNSPacket`** para codificar/decodificar y para la
  semántica DNS (CNAME, HTTPS RR, blocklist). DoQ solo agrega/quita el prefijo
  de longitud y mueve bytes por un stream.
- **D3 - FFI nuevo, no `NeqoHttp3Conn`.** `Http3Client` no puede hacer DoQ
  (ALPN y framing son de HTTP/3). Se agrega `NeqoDoQConn` en Rust sobre
  `neqo_transport::Connection`, imitando el patrón de ownership `RefPtr`,
  `process_input` / `process_output_and_send` y callbacks `SendFunc` /
  `SetTimerFunc` que ya usa `neqo_glue`.
- **D4 - I/O en el hilo de TRR.** `nsIUDPSocket::AsyncListen` entrega
  `nsIUDPMessage` en el hilo que llamó, y `SendWithAddress` se puede llamar
  fuera del socket thread (despacha internamente,
  `netwerk/base/nsUDPSocket.cpp:1149`, `:1217`). Así `DoQTransaction` corre en
  `TRR::Target()` (socket thread por defecto, o el hilo "TRR Background") sin
  carreras con `TRR`.
- **D5 - Bootstrap sin recursión.** El hostname del servidor DoQ se resuelve
  con `nsIDNSService::AsyncResolveNative` + `RESOLVE_DISABLE_TRR`, o con
  `network.trr.bootstrapAddr` (pref oculta que ya lee
  `TRRService.cpp:400-402`). Nunca se resuelve el servidor DoQ usando DoQ.
- **D6 - Autenticación TLS.** `NeqoDoQConn` expone `AuthenticationNeeded` y
  `PeerAuthenticated`, igual que HTTP/3. La verificación del certificado debe
  reutilizar la maquinaria NSS de `QuicSocketControl`; el borrador deja ese
  enganche marcado como TODO (es la parte más delicada, §8).
- **D7 - Reuso de conexión.** RFC 9250 §5.5.1 recomienda una conexión
  persistente. El borrador implementa una conexión por transacción (simple y
  correcto) y deja el pool en `TRRService` como fase 2, detrás de
  `network.trr.quic.connection_reuse` (documentado, no implementado).
- **D8 - Fallback.** Si DoQ falla y el modo es TRR-first, TRR ya cae a DNS
  nativo; si es TRR-only, falla. No se implementa fallback DoQ->DoT (RFC 9250
  §5.2 lo permite, no lo exige).

### 6.3 Flujo de una query DoQ

1. `TRR::Run()` -> `SendHTTPRequest()` codifica `body` con `DNSPacket`.
2. Si `network.trr.quic.enabled` y la URI es `quic://`, se llama
   `TRR::SendDoQRequest(body)`.
3. `DoQTransaction::Start(body)`:
   a. parsea `quic://host[:port]` (puerto por defecto 853);
   b. si `host` es IP literal -> `NetAddr::InitFromString`; si no,
      `AsyncResolveNative(host, ..., RESOLVE_DISABLE_TRR, this)`;
   c. crea `nsIUDPSocket`, `InitWithAddress` con la familia del peer y
      `AsyncListen(this)`;
   d. crea `NeqoDoQConn(server_name=host, local, remote,
      idle_timeout=network.trr.quic.idle_timeout)`;
   e. `AppendMessage()` (framing RFC 9250) y `SendQuery()`: abre el stream
      bidi 0, escribe los bytes y hace FIN;
   f. `ProcessOutput()` manda los datagramas QUIC y arma el timer.
4. `OnPacketReceived(socket, message)`: `ProcessInput(from, data)`,
   `DrainEvents()`, `ProcessOutput()`.
5. `RecvStreamReadable`: lee bytes del stream, `ExtractMessage()`; cuando hay
   un mensaje completo llama `TRR::OnDoQResponse(NS_OK, message)`.
6. `TRR::OnDoQResponse` alimenta `DNSPacket` (vía `nsCStringInputStream`) y
   ejecuta el mismo `On200Response(nullptr)` que el camino DoH; los errores
   pasan por `FailData`.
7. `TRR::Cancel()` cierra la conexión con `DOQ_REQUEST_CANCELLED`
   (STOP_SENDING, §4.3.1) y cancela el timer.

### 6.4 Prefs nuevas

| Pref | Tipo | Default | Uso |
|---|---|---|---|
| `network.trr.quic.enabled` | bool | `false` | Usar DoQ para TRR |
| `network.trr.quic.uri` | String | `quic://dns.adguard-dns.com` | Servidor DoQ (host/puerto) |
| `network.trr.quic.idle_timeout` | uint32 (s) | `30` | Idle timeout QUIC |
`network.trr.mode` sigue mandando: `0` apaga TRR (y por lo tanto DoQ); `2`/`3`
habilitan DoH o DoQ según `network.trr.quic.enabled`. El pool de conexiones
(fase 2) usaría una pref `network.trr.quic.connection_reuse`, no incluida en el
borrador.

### 6.5 Archivos a tocar

| Archivo | Cambio |
|---|---|
| `modules/libpref/init/StaticPrefList.yaml` | prefs de §6.4 |
| `netwerk/dns/TRR.h`, `TRR.cpp` | rama DoQ en `SendHTTPRequest`, `SendDoQRequest`, `OnDoQResponse`, cancelación |
| `netwerk/dns/TRRServiceBase.h`, `TRRServiceBase.cpp` | aceptar esquema `quic://`, preferir `network.trr.quic.uri`, no crear `nsHttpConnectionInfo` para DoQ |
| `netwerk/dns/TRRService.cpp` | observar cambios de `network.trr.quic.*` |
| `netwerk/dns/DoQFraming.h/.cpp` | framing 2 octetos (lógica pura, testeable) |
| `netwerk/dns/DoQTransaction.h/.cpp` | driver UDP + QUIC + timer + callback a TRR |
| `netwerk/dns/moz.build` | nuevos fuentes |
| `netwerk/socket/neqo_glue/src/doq.rs` | `NeqoDoQConn` sobre `neqo_transport` |
| `netwerk/socket/neqo_glue/src/lib.rs` | `mod doq;`, helpers compartidos `pub(crate)` |
| `netwerk/test/gtest/TestDoQFraming.cpp` | test unitario del framing |

---

## 7. Patch en borrador

`patches/doq-draft.patch` aplica con `patch -p1` sobre la fuente 164.0a1
(18 archivos, 1429 líneas de diff). Incluye todo lo de §6.5. **No se
compiló**: no hay clang/Rust/mach en este host, y un `g++ -fsyntax-only`
aislado no puede resolver el grafo de headers de Gecko sin un build
configurado (`evidence/doq-patch-check.log`). Se verificó:

- `patch --dry-run -p1` sobre una copia limpia de los archivos tocados;
- balance de llaves/paréntesis y estructura con un chequeo propio;
- que los símbolos nuevos existen donde el patch dice (`grep`);
- el framing (`DoQFraming.h/.cpp`) es lógica pura de C++ y sí se compiló y
  ejecutó con `g++` en un arnés standalone, 12 chequeos, 0 fallos
  (`evidence/doq-framing-test.log`);
- revisión estructural de los archivos nuevos (balance de llaves, métodos
  declarados vs definidos, acuerdo FFI C++/Rust, guards, columnas)
  (`evidence/doq-draft-review.log`).

Limitaciones explícitas del borrador:

- La autenticación del certificado del servidor DoQ está marcada TODO
  (D6): el código llama a `PeerAuthenticated()` con el resultado que reciba
  del `QuicSocketControl` en una revisión posterior.
- No hay pool de conexiones (D7).
- No hay fallback DoQ->DoT (D8).
- El Rust no se compiló ni se corrió `cargo fmt/clippy`.

---

## 8. Riesgos

1. **Autenticación TLS**: es la parte más delicada. `neqo` hace el handshake,
   pero la verificación del certificado y la integración con NSS viven en
   `QuicSocketControl`/`Http3Session`. Repetir eso para DoQ puede duplicar
   código; conviene extraer una interfaz común.
2. **Ownership y threading**: `TRR` vive en el hilo TRR; los callbacks del
   socket y el timer deben correr en el mismo hilo, y la cancelación no puede
   destruir la transacción a mitad de un callback (usar `RefPtr` local).
3. **Reuso**: sin pool, cada query paga un handshake 1-RTT. Es correcto pero
   lento; RFC 9250 §5.5.1 lo desaconseja.
4. **Bootstrap**: si la resolución del hostname DoQ recursa en TRR, no hay
   servicio. Debe usar resolución nativa/`bootstrapAddr`.
5. **Puerto 853/UDP bloqueado** por redes corporativas. Hace falta fallback
   claro a DoH (y visibilidad en `about:networking`).
6. **ID 0 y CNAME**: `DNSPacket` ya pone ID 0, pero `FollowCname` reencodea
   sobre el mismo buffer; hay que garantizar que cada stream nuevo lleve su
   propio mensaje completo con framing.
7. **MAX_SIZE 3200**: suficiente para resolución stub, insuficiente para
   transferencias de zona (§4.6). Requiere buffer dinámico si algún día se
   soporta AXFR/IXFR.
8. **Padding**: sin padding, los tamaños filtran el nombre consultado
   (§5.4). La primera versión puede reusar `network.trr.padding` de DoH.
9. **0-RTT**: no se usa en el borrador (más seguro). Si se agrega, solo para
   queries replayable (§4.5).
10. **Métrica/telemetría**: `trr_http_version` no aplica a DoQ; hace falta
    una etiqueta nueva para no mentir en Glean.

---

## 9. Requisitos de build y prueba

No alcanza con este host: falta `clang`, `rustc`, `cargo`, `mach bootstrap`
y espacio (un build de Firefox + Rust pide decenas de GB; acá hay 29 GB).

```bash
# En una máquina con toolchain:
./mach bootstrap          # clang, rust, etc.
./mach build
./mach run
# prefs para probar contra AdGuard:
#   network.trr.mode = 3
#   network.trr.quic.enabled = true
#   network.trr.quic.uri = quic://dns.adguard-dns.com
```

Pruebas recomendadas:

- `./mach gtest TestDoQFraming` para el framing.
- xpcshell con un servidor DoQ local (el árbol ya trae
  `netwerk/test/http3server`, un servidor neqo; habría que agregarle ALPN
  `doq` o un modo DoQ).
- `about:networking#dns` y qlog (`network.http.http3.qlog_dir` no aplica;
  agregar `network.trr.quic.qlog_dir` si se quiere inspeccionar DoQ).
- Captura con `tcpdump -i any udp port 853` para ver ALPN/streams.

---

## 10. Qué se verificó acá (y qué no)

| Verificación | Resultado | Log |
|---|---|---|
| `dns.adguard-dns.com` resuelve | Sí: 94.140.14.14/15.15, 2a10:50c0::ad1/ad2:ff | `doq-adguard-resolution.log` |
| UDP/853 responde QUIC | Sí: Version Negotiation (v1, v2, GREASE) | `doq-udp-probe.log` |
| Handshake DoQ (ALPN `doq`) | **No** (sin cliente QUIC) | `doq-tooling.log` |
| DoT/TCP/853 y DoH/TCP/443 funcionan | Sí, con respuesta DNS real | `doq-dot-probe.log`, `doq-doh-probe.log` |
| Firefox tiene código DoQ | **No** (grep) | `doq-source-read.log` |
| neqo-transport vendoreado | Sí, v0.37.0 | `doq-source-read.log` |
| Prefijo de longitud compilado y probado | Sí (harness g++, ver `doq-framing-test.log`) | - |
| Patch aplica y reproduce el borrador | Sí (`patch -p1`, `diff -r` idéntico) | `doq-patch-check.log` |
| Revisión estructural del patch | Sí, 0 hallazgos | `doq-draft-review.log` |
| Patch compila | **No** (sin toolchain) | `doq-patch-check.log` |

---

## 11. Referencias

- RFC 9250, DNS over Dedicated QUIC Connections.
- RFC 9000 (QUIC), RFC 9001 (TLS para QUIC), RFC 8484 (DoH), RFC 7858 (DoT),
  RFC 8310 (perfiles DoT), RFC 7830/8467 (padding).
- AdGuard DNS KB, "Known DNS Providers".
- Firefox 164.0a1: `netwerk/dns/TRR.cpp`, `netwerk/dns/TRRService*.cpp`,
  `netwerk/dns/DNSPacket.cpp`, `netwerk/protocol/http/Http3Session.cpp`,
  `netwerk/socket/neqo_glue/`, `third_party/rust/neqo-transport`.
