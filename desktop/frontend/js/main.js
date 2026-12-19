// Ponto de entrada: roteamento por hash, tema, ocultar valores, bloqueio por PIN ou senha,
// status da IA, conversa flutuante, busca (Ctrl K) e importação por arrastar.

import { api, confirmDialog, esc, setHideValues, toast, valuesHidden, $, $$ } from "./core.js";
import { ask, mountChat } from "./chat.js";
import { importFile } from "./views/transacoes.js";
import { importB3 } from "./views/carteira.js";

// Cada tela é um módulo carregado na primeira visita
const ROUTES = {
  inicio: () => import("./views/inicio.js"),
  ativos: () => import("./views/ativos.js"),
  watchlist: () => import("./views/watchlist.js"),
  comparar: () => import("./views/comparar.js"),
  transacoes: () => import("./views/transacoes.js"),
  orcamento: () => import("./views/orcamento.js"),
  carteira: () => import("./views/carteira.js"),
  contas: () => import("./views/contas.js"),
  metas: () => import("./views/metas.js"),
  alertas: () => import("./views/alertas.js"),
  assistente: () => import("./views/assistente.js"),
  ajustes: () => import("./views/ajustes.js"),
};

const outlet = $("#view");
let navToken = 0;

async function route() {
  if (!$("#lock-screen").hidden) return;
  const [name = "inicio", ...params] = location.hash.slice(1).split("/").map(decodeURIComponent);
  const view = ROUTES[name] ? name : "inicio";
  $$(".nav-item").forEach((a) => {
    if (a.dataset.view === view) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  $("#tooltip").hidden = true;

  // Cada navegação ganha um contêiner novo; respostas de telas antigas não sobrescrevem a atual
  const token = ++navToken;
  const section = document.createElement("section");
  section.className = "view";
  outlet.replaceChildren(section);
  outlet.parentElement.scrollTop = 0;
  try {
    const mod = await ROUTES[view]();
    if (token !== navToken) return;
    await mod.render(section, params, { refreshStatus: loadStatus, applyLockStatus });
  } catch (e) {
    if (token === navToken) section.innerHTML = `<p class="empty">Erro ao abrir a tela: ${esc(e.message)}</p>`;
    console.error(e);
  }
}

window.addEventListener("hashchange", route);

// ── Tema ────────────────────────────────────────────────

// A preferência fica no config.yaml (a janela roda em modo privado e não guarda localStorage)
function applyTheme(theme) {
  if (theme === "light" || theme === "dark") document.documentElement.dataset.theme = theme;
  else delete document.documentElement.dataset.theme;
}
const isDark = () => {
  const t = document.documentElement.dataset.theme;
  return t ? t === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
};
$("#theme-toggle").addEventListener("click", () => {
  const next = isDark() ? "light" : "dark";
  applyTheme(next);
  api("/api/settings/theme", { method: "PUT", body: { theme: next } }).catch(() => {});
});

// ── Status da IA ────────────────────────────────────────

async function loadStatus() {
  const el = $("#ai-status");
  try {
    const s = await api("/api/status");
    applyTheme(s.theme);
    const detail = [s.llm.provider, s.llm.model].filter(Boolean).join(", ");
    el.className = "ai-status " + (s.llm.available ? "on" : "off");
    $("#ai-label").textContent = s.llm.available ? "IA conectada" : "IA desconectada";
    $("#ai-detail").textContent = detail;
    $("#chat-drawer-status").textContent = s.llm.available ? ` · ${detail}` : " · IA desconectada";
    el.title = `Dados em: ${s.data_dir}`;
  } catch {
    el.className = "ai-status off";
    $("#ai-label").textContent = "Status da IA indisponível";
  }
}

// ── Ocultar valores ─────────────────────────────────────

function applyHideValues(on) {
  setHideValues(on);
  const btn = $("#hide-toggle");
  btn.setAttribute("aria-pressed", String(on));
  btn.title = on ? "Mostrar valores" : "Ocultar valores";
  btn.setAttribute("aria-label", btn.title);
  $("use", btn).setAttribute("href", on ? "#i-eye-off" : "#i-eye");
}
$("#hide-toggle").addEventListener("click", () => {
  applyHideValues(!valuesHidden());
  api("/api/settings/hide-values", { method: "PUT", body: { hide_values: valuesHidden() } }).catch(() => {});
  route(); // redesenha a tela com os valores mascarados (ou não)
});

// ── Bloqueio por PIN ou senha ───────────────────────────
// Com o banco cifrado, o app abre "lacrado" e pede a senha; depois, o PIN (se houver)
// bloqueia a tela após um tempo sem uso.

const lockScreen = $("#lock-screen");
let lockMode = "pin";

function setLockMode(st) {
  lockMode = st && st.sealed ? "password" : "pin";
  const input = $("#lock-pin");
  const note = $("#lock-note");
  const hello = Boolean(st && st.hello) && lockMode === "pin"; // o Hello não abre o banco cifrado
  $("#lock-hello").hidden = !hello;
  input.classList.toggle("is-password", lockMode === "password");
  if (lockMode === "password") {
    $("#lock-hint").textContent = "Digite a senha do Stonks AI para abrir seus dados.";
    input.removeAttribute("inputmode");
    input.removeAttribute("pattern");
    input.maxLength = 128;
    input.setAttribute("aria-label", "Senha");
    // Arquivo que não abre sem senha, mas ninguém definiu senha neste PC: talvez corrompido
    note.hidden = Boolean(st.password_expected);
    note.textContent = "Se a senha foi definida em outro computador, digite-a aqui. Se você nunca definiu uma senha, "
      + "o arquivo de dados pode estar corrompido: veja \"Solução de problemas\" na documentação.";
  } else {
    $("#lock-hint").textContent = hello
      ? "Use o Windows Hello ou digite seu PIN para ver suas finanças."
      : "Digite seu PIN para ver suas finanças.";
    input.setAttribute("inputmode", "numeric");
    input.setAttribute("pattern", "[0-9]*");
    input.maxLength = 8;
    input.setAttribute("aria-label", "PIN");
    note.hidden = true;
  }
}

// O diálogo do Windows Hello abre sozinho uma vez por bloqueio, e só com a janela em uso:
// nunca com o app na bandeja, nem logo depois de a pessoa clicar em "Bloquear agora".
let helloPending = false;

function autoHello() {
  if (!helloPending || lockScreen.hidden || $("#lock-hello").hidden || !document.hasFocus()) return;
  unlockWithHello();
}

async function unlockWithHello() {
  helloPending = false;
  const btn = $("#lock-hello");
  if (btn.disabled) return;
  btn.disabled = true;
  $("#lock-error").hidden = true;
  try {
    await api("/api/lock/unlock-hello", { method: "POST" });
    if (!lockScreen.hidden) unlocked(); // o PIN pode ter sido digitado com o diálogo aberto
  } catch (ex) {
    showLockError(ex.message);
  } finally {
    btn.disabled = false;
  }
}

function showLockError(message) {
  $("#lock-error").textContent = message;
  $("#lock-error").hidden = false;
  $("#lock-pin").value = "";
  $("#lock-pin").focus();
}

function unlocked() {
  lockScreen.hidden = true;
  route();
  loadStatus();
  watchUpdate();
}

async function showLock(st, { auto = true } = {}) {
  setLockMode(st || await api("/api/lock").catch(() => null));
  if (!lockScreen.hidden) return;
  closeChat();
  outlet.replaceChildren(); // nada de dados por trás da tela de bloqueio
  lockScreen.hidden = false;
  $("#lock-error").hidden = true;
  $("#lock-pin").value = "";
  $("#lock-pin").focus();
  helloPending = auto;
  autoHello();
}

function applyLockStatus(lock) {
  $("#lock-now").hidden = !lock.enabled;
  if (lock.locked) showLock(lock);
}

window.addEventListener("stonks:locked", () => showLock());
$("#lock-now").addEventListener("click", async () => {
  const st = await api("/api/lock/lock", { method: "POST" }).catch(() => null);
  showLock(st, { auto: false });
});
$("#lock-hello").addEventListener("click", unlockWithHello);
window.addEventListener("focus", autoHello);
$("#lock-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const value = $("#lock-pin").value;
  try {
    if (lockMode === "password") await api("/api/lock/open", { method: "POST", body: { password: value } });
    else await api("/api/lock/unlock", { method: "POST", body: { pin: value } });
    unlocked();
  } catch (ex) {
    showLockError(ex.message);
  }
});

// ── Atualização automática ──────────────────────────────
// O app instalado procura e baixa a versão nova sozinho ao abrir; aqui só aparece o aviso
// quando ela está pronta (e o botão para instalar na hora, em vez de na próxima abertura).

const banner = $("#update-banner");
let updateWatching = false;
let updateVersion = "";

async function watchUpdate() {
  if (updateWatching) return;
  updateWatching = true;
  for (let i = 0; i < 90; i++) { // até ~15 minutos baixando
    let u;
    try { u = await api("/api/update"); } catch { break; }
    if (!u.supported || !u.enabled) break;
    if (u.status === "ready") {
      updateVersion = u.version;
      $("#update-text").textContent = `A versão ${u.version} do Stonks AI foi baixada. `
        + "Ela é instalada quando você abrir o app de novo, ou agora, se preferir.";
      banner.hidden = false;
      break;
    }
    if (!["idle", "checking", "downloading"].includes(u.status)) break;
    await new Promise((r) => setTimeout(r, 10000));
  }
  updateWatching = false;
}

$("#update-dismiss").addEventListener("click", () => { banner.hidden = true; });
$("#update-now").addEventListener("click", async () => {
  const ok = await confirmDialog({
    title: "Atualizar agora?",
    message: `O app fecha, instala a versão ${updateVersion} e abre de novo sozinho em alguns segundos. Seus dados não são tocados.`,
    confirmLabel: "Atualizar", danger: false,
  });
  if (!ok) return;
  try {
    await api("/api/update/install", { method: "POST" });
    $("#update-text").textContent = "Instalando a atualização… o app reabre sozinho.";
    $("#update-now").disabled = true;
  } catch (e) {
    toast(e.message, "error");
  }
});

// ── Conversa flutuante ──────────────────────────────────

const drawer = $("#chat-drawer");
let drawerChat = null;

function openChat() {
  if (!drawerChat) drawerChat = mountChat($("#chat-drawer-body"), { compact: true });
  drawer.hidden = false;
  $("#chat-open").setAttribute("aria-expanded", "true");
  drawerChat.focus();
}
function closeChat() {
  drawer.hidden = true;
  $("#chat-open").setAttribute("aria-expanded", "false");
}
$("#chat-open").addEventListener("click", () => (drawer.hidden ? openChat() : closeChat()));
$("#chat-close").addEventListener("click", closeChat);
$("#chat-expand").addEventListener("click", closeChat);
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !drawer.hidden) closeChat(); });
// Botões "Entender com a IA" das telas mandam a pergunta pronta
window.addEventListener("stonks:ask", (e) => { openChat(); ask(e.detail); });
// Lançamento confirmado no chat: a tela aberta atrás é redesenhada (a do Assistente não precisa)
window.addEventListener("stonks:changed", () => { if (!location.hash.startsWith("#assistente")) route(); });

// ── Busca de ativo (Ctrl K) ─────────────────────────────

const dialog = $("#search-dialog");
function openSearch() {
  if (dialog.open) return;
  $("#search-input").value = "";
  dialog.showModal();
  $("#search-input").focus();
}
$("#search-open").addEventListener("click", openSearch);
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openSearch(); }
});
dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); });
$("#search-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const ticker = $("#search-input").value.trim().toUpperCase();
  if (!ticker) return;
  dialog.close();
  location.hash = `#ativos/${encodeURIComponent(ticker)}`;
});

// ── Importar extrato arrastando para a janela ───────────

const overlay = $("#drop-overlay");
let dragDepth = 0;
const hasFiles = (e) => [...(e.dataTransfer?.types || [])].includes("Files");
window.addEventListener("dragenter", (e) => {
  if (!hasFiles(e)) return;
  e.preventDefault();
  dragDepth += 1;
  overlay.hidden = false;
});
window.addEventListener("dragover", (e) => { if (hasFiles(e)) e.preventDefault(); });
window.addEventListener("dragleave", () => {
  dragDepth = Math.max(0, dragDepth - 1);
  if (!dragDepth) overlay.hidden = true;
});
window.addEventListener("drop", async (e) => {
  if (!hasFiles(e)) return;
  e.preventDefault();
  dragDepth = 0;
  overlay.hidden = true;
  const files = [...e.dataTransfer.files];
  if (!files.length) return;
  // Extratos da B3 vão para a carteira; o resto é extrato de banco
  const b3 = files.filter((f) => /^(negociacao|movimentacao)/i.test(f.name));
  if (b3.length) {
    for (const f of b3) await importB3(f);
    if (location.hash.startsWith("#carteira")) route();
    else location.hash = "#carteira";
    return;
  }
  const result = await importFile(files[0]);
  if (result && result.imported) {
    if (location.hash.startsWith("#transacoes")) route();
    else location.hash = "#transacoes";
  }
});

// Tema, máscara e bloqueio antes da primeira tela; o status da IA (mais lento) vem em paralelo
(async () => {
  try {
    const b = await api("/api/boot");
    applyTheme(b.theme);
    applyHideValues(b.hide_values);
    applyLockStatus(b.lock);
    if (!b.lock.locked) watchUpdate();
  } catch { /* segue sem as preferências */ }
  route();
  loadStatus();
})();
