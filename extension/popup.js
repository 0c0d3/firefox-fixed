"use strict";

const content = document.getElementById("content");
const empty = document.getElementById("empty");

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) {
    node.className = className;
  }
  if (text !== undefined && text !== null) {
    node.textContent = String(text);
  }
  return node;
}

function formatDate(ms) {
  if (typeof ms !== "number" || !Number.isFinite(ms)) {
    return "desconocida";
  }
  return new Intl.DateTimeFormat("es", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(ms));
}

function formatFingerprint(hex) {
  if (!hex) {
    return "no expuesta";
  }
  // Firefox returns the SHA-256 fingerprint as hex without separators.
  // Normalize first (in case a future version adds separators), then group
  // it in pairs for readability.
  const clean = String(hex).replace(/[^0-9a-f]/gi, "").toUpperCase();
  return (clean.match(/.{1,2}/g) || [clean]).join(":");
}

function addRow(dl, label, value, mono = false) {
  dl.append(el("dt", null, label));
  const dd = el("dd", mono ? "mono" : null, value);
  dl.append(dd);
}

function stateBadge(record) {
  const problems = [];
  if (record.isUntrusted) {
    problems.push("cadena no confiable");
  }
  if (record.isNotValidAtThisTime) {
    problems.push("fuera de validez");
  }
  if (record.isDomainMismatch) {
    problems.push("dominio no coincide");
  }
  if (problems.length) {
    return { text: "Inválido: " + problems.join(" · "), tone: "error" };
  }
  if (record.state === "secure") {
    return { text: "TLS seguro", tone: "ok" };
  }
  if (record.state === "weak") {
    return { text: "TLS débil", tone: "warn" };
  }
  return { text: "Estado: " + record.state, tone: "warn" };
}

function evBadge(record) {
  if (record.isExtendedValidation === true) {
    return { text: "Indicador EV de Firefox: sí", tone: "ok" };
  }
  if (record.isExtendedValidation === false) {
    return { text: "Indicador EV de Firefox: no", tone: "neutral" };
  }
  return { text: "Indicador EV: desconocido", tone: "neutral" };
}

function render(record) {
  const cert = record.certificate || {};
  const isEV = record.isExtendedValidation === true;
  document.body.dataset.ev = isEV ? "true" : "false";

  const card = el("section", "card");

  let host = record.url;
  try {
    host = new URL(record.url).host;
  } catch {
    // Keep the raw URL if it cannot be parsed.
  }
  card.append(el("h2", "site", host));

  const badges = el("div", "badges");
  const state = stateBadge(record);
  const stateNode = el("span", "badge", state.text);
  stateNode.dataset.tone = state.tone;
  badges.append(stateNode);
  const ev = evBadge(record);
  const evNode = el("span", "badge", ev.text);
  evNode.dataset.tone = ev.tone;
  badges.append(evNode);
  card.append(badges);

  // The signer block is the only element that may use the dark blue
  // #0a2540, and only when Firefox reports a positive EV indicator.
  const signer = el("div", isEV ? "signer ev" : "signer");
  signer.append(
    el(
      "span",
      "signer-label",
      isEV ? "Institución firmante (EV)" : "Firmante del certificado"
    )
  );
  const signerName = cert.organization || cert.issuerOrganization;
  signer.append(el("strong", "signer-name", signerName || "Desconocida"));

  if (cert.organization && cert.issuerOrganization) {
    if (cert.organization !== cert.issuerOrganization) {
      signer.append(
        el("p", "signer-note", "CA emisora: " + cert.issuerOrganization)
      );
    }
  } else if (!cert.organization && cert.issuerOrganization) {
    signer.append(
      el(
        "p",
        "signer-note",
        "El sujeto no trae O=; se muestra la organización de la CA emisora."
      )
    );
  }
  card.append(signer);

  const dl = el("dl");
  addRow(dl, "Sujeto", cert.subject || "no expuesto");
  addRow(dl, "Emisor", cert.issuer || "no expuesto");
  addRow(
    dl,
    "Validez",
    `${formatDate(cert.validity?.start)} → ${formatDate(cert.validity?.end)}`
  );
  addRow(dl, "SHA-256", formatFingerprint(cert.fingerprintSha256), true);
  addRow(dl, "Serie", cert.serialNumber || "no expuesta", true);
  addRow(dl, "TLS", record.protocolVersion || "no expuesto");
  addRow(dl, "Cifrado", record.cipherSuite || "no expuesto");
  addRow(dl, "Cadena", `${record.chainLength} certificado(s)`);
  card.append(dl);

  const note = el("p", isEV ? "ev-note ev-true" : "ev-note");
  if (isEV) {
    note.append(el("strong", null, "EV según Firefox. "));
    note.append(
      document.createTextNode(
        "El indicador lo calcula Firefox; esta extensión no recibe los OIDs de política y no puede verificarlo por sí misma."
      )
    );
  } else {
    note.append(el("strong", null, "Sin verificación EV. "));
    note.append(
      document.createTextNode(
        "La API de extensiones no expone los OIDs de política EV; el indicador de Firefox es " +
          (record.isExtendedValidation === false
            ? "negativo"
            : "desconocido") +
          "."
      )
    );
  }
  card.append(note);

  content.replaceChildren(card);
}

function sameOrigin(a, b) {
  try {
    return new URL(a).origin === new URL(b).origin;
  } catch {
    return false;
  }
}

async function main() {
  const tabs = await browser.tabs.query({
    active: true,
    currentWindow: true,
  });
  const tab = tabs[0];
  if (!tab || tab.id === undefined) {
    return;
  }
  const key = "tab-" + tab.id;
  const stored = await browser.storage.session.get(key);
  const record = stored[key];
  // The record may belong to a previous page of this tab (the background
  // script only sees HTTPS responses). Do not show another site's
  // certificate: require the record to match the tab's current origin.
  if (!record || !tab.url || !sameOrigin(record.url, tab.url)) {
    empty.hidden = false;
    return;
  }
  empty.hidden = true;
  render(record);
}

main().catch((error) => {
  empty.hidden = false;
  empty.textContent = "No se pudo leer la información: " + error;
});
