// Ajustes: modelo da IA local (Ollama), bloqueio por PIN, senha do app (banco cifrado),
// backup e informações do sistema.

import { api, confirmDialog, esc, formDialog, icon, toast, $ } from "../core.js";

const REASONS = { manual: "Manual", auto: "Automático", antes: "Antes de restaurar" };

const sizeText = (bytes) => bytes < 1024 * 1024
  ? `${Math.max(1, Math.round(bytes / 1024))} KB`
  : `${(bytes / 1024 / 1024).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} MB`;

const whenText = (iso) => new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" }).format(new Date(iso));

function setupBackups(root) {
  const list = $("#backup-list", root);

  const load = async () => {
    try {
      const { items } = await api("/api/backups");
      if (!items.length) {
        list.innerHTML = `<p class="empty">Nenhum backup ainda. O primeiro automático é criado ao abrir o app.</p>`;
        return;
      }
      list.innerHTML = `<table class="table">
        <thead><tr><th>Data</th><th>Tipo</th><th class="num">Tamanho</th><th class="actions"><span class="sr-only">Ações</span></th></tr></thead>
        <tbody>${items.map((b) => `<tr data-name="${esc(b.name)}">
          <td class="nowrap">${whenText(b.created_at)}</td>
          <td>${esc(REASONS[b.reason] || b.reason)}${b.encrypted ? ` <span class="muted small">· com senha</span>` : ""}</td>
          <td class="num">${sizeText(b.size_bytes)}</td>
          <td class="actions"><button class="btn" type="button" data-restore>Restaurar</button></td>
        </tr>`).join("")}</tbody></table>`;
      list.querySelectorAll("[data-restore]").forEach((b) => b.addEventListener("click", () => {
        const row = b.closest("tr");
        restore(`/api/backups/${encodeURIComponent(row.dataset.name)}/restore`, undefined,
          `de ${row.cells[0].textContent}`);
      }));
    } catch (e) {
      list.innerHTML = `<p class="empty">${esc(e.message)}</p>`;
    }
  };

  // Restaurar troca todos os dados; o estado atual é salvo antes para poder voltar.
  // Backup cifrado com outra senha: a API responde 428 e o app pede a senha dele.
  const restore = async (path, raw, label) => {
    const ok = await confirmDialog({
      title: "Restaurar este backup?",
      message: `Os dados atuais serão substituídos pelos do backup ${label}. Antes disso, o app salva uma cópia de como está agora, para você poder voltar.`,
      confirmLabel: "Restaurar",
    });
    if (!ok) return;
    const send = (password) => (raw !== undefined
      ? api(path, { method: "POST", raw, headers: password ? { "X-Backup-Password": encodeURIComponent(password) } : {} })
      : api(path, { method: "POST", body: password ? { password } : undefined }));
    const done = () => {
      toast("Backup restaurado. Recarregando…");
      setTimeout(() => location.reload(), 900);
    };
    try {
      await send();
      done();
    } catch (e) {
      if (e.status !== 428) {
        toast(`Não foi possível restaurar: ${e.message}`, "error");
        return;
      }
      const restored = await formDialog({
        title: "Senha do backup", intro: e.message, submitLabel: "Restaurar",
        fields: [{ name: "password", label: "Senha do backup", type: "password", required: true, autofocus: true }],
        onSubmit: (v) => send(v.password),
      });
      if (restored) done();
    }
  };

  const nowBtn = $("#backup-now", root);
  nowBtn.addEventListener("click", async () => {
    nowBtn.disabled = true;
    try {
      await api("/api/backups", { method: "POST" });
      toast("Backup criado.");
      load();
    } catch (err) {
      toast(err.message, "error");
    } finally {
      nowBtn.disabled = false;
    }
  });
  $("#backup-folder", root).addEventListener("click", () =>
    api("/api/backups/open-folder", { method: "POST" }).catch((err) => toast(err.message, "error")));
  $("#restore-input", root).addEventListener("change", (e) => {
    const file = e.target.files[0];
    e.target.value = "";
    if (file) restore("/api/backups/restore-file", file, `"${file.name}"`);
  });
  load();
}

const TIMEOUTS = [[0, "Só ao abrir o app"], [5, "Após 5 minutos sem uso"], [10, "Após 10 minutos sem uso"],
  [30, "Após 30 minutos sem uso"], [60, "Após 1 hora sem uso"]];

// Bandeja do Windows: o app continua rodando com a janela fechada, para os alertas de preço-alvo
function setupBackground(panel) {
  const paint = (b) => {
    panel.innerHTML = `
      <h2>Segundo plano</h2>
      <div class="form-grid">
        <label class="check"><input type="checkbox" name="close_to_tray" ${b.close_to_tray ? "checked" : ""}>
          Ao fechar a janela, continuar na bandeja do Windows (perto do relógio)</label>
        <label class="check"><input type="checkbox" name="start_with_windows" ${b.start_with_windows ? "checked" : ""} ${b.autostart_supported ? "" : "disabled"}>
          Abrir com o Windows, já na bandeja</label>
      </div>
      <p class="muted small">Na bandeja, o app avisa com uma notificação quando um ativo da watchlist chega ao preço-alvo
        (verifica a cada 5 minutos no horário de pregão). Para fechar de vez, clique no ícone com o botão direito e escolha Sair.
        ${b.autostart_supported ? "" : "Abrir com o Windows só funciona no app instalado."}</p>`;
    panel.querySelectorAll("input[type=checkbox]").forEach((el) => el.addEventListener("change", async () => {
      const body = {
        close_to_tray: $("input[name=close_to_tray]", panel).checked,
        start_with_windows: $("input[name=start_with_windows]", panel).checked,
      };
      try { paint(await api("/api/settings/background", { method: "PUT", body })); toast("Ajuste salvo."); }
      catch (e) { toast(e.message, "error"); paint(b); }
    }));
  };
  api("/api/settings/background").then(paint).catch((e) => { panel.innerHTML = `<p class="empty">${esc(e.message)}</p>`; });
}

function setupLock(panel, applyLockStatus) {
  const paint = (st) => {
    applyLockStatus(st);
    panel.innerHTML = `
      <div class="panel-head"><h2>Bloqueio por PIN</h2>
        <div class="toolbar">${st.enabled
          ? `<button class="btn" type="button" data-pin="remove">Remover PIN</button>
             <button class="btn btn-primary" type="button" data-pin="change">Trocar PIN</button>`
          : `<button class="btn btn-primary" type="button" data-pin="set">${icon("lock")}<span>Definir PIN</span></button>`}
        </div>
      </div>
      <p class="muted small">${st.enabled
        ? "O app pede o PIN ao abrir e depois de um tempo sem uso. Use o cadeado no topo para bloquear na hora."
        : "Sem PIN, qualquer pessoa que usar este computador consegue abrir o app e ver suas finanças."}
        O PIN protege a tela do app; para criptografar os arquivos, defina a senha do app abaixo.</p>
      ${st.enabled ? `<label class="field narrow"><span>Bloquear de novo</span><select name="lock-timeout">${TIMEOUTS.map(([v, l]) =>
        `<option value="${v}" ${v === st.timeout_minutes ? "selected" : ""}>${l}</option>`).join("")}</select></label>
        <label class="check"><input type="checkbox" name="hello" ${st.hello ? "checked" : "disabled"}>
          Desbloquear com o Windows Hello (rosto, digital ou PIN do Windows)</label>
        <p class="muted small" id="hello-note">O PIN do app continua valendo, para quando o leitor falhar.
          Quem sabe o PIN deste usuário do Windows também consegue desbloquear o app.${st.encrypted
            ? " Ao abrir o app, a senha continua sendo pedida." : ""}</p>` : ""}`;

    if (st.enabled) setupHello(st);
    panel.querySelectorAll("[data-pin]").forEach((b) => b.addEventListener("click", () => editPin(b.dataset.pin)));
    const sel = $("select[name=lock-timeout]", panel);
    if (sel) sel.addEventListener("change", async () => {
      try { paint(await api("/api/lock/timeout", { method: "PUT", body: { minutes: Number(sel.value) } })); toast("Tempo de bloqueio salvo."); }
      catch (e) { toast(e.message, "error"); }
    });
  };

  const setupHello = async (st) => {
    const box = $("input[name=hello]", panel);
    box.addEventListener("change", async () => {
      const on = box.checked;
      box.disabled = true; // ligar abre o diálogo do Windows, que confere a pessoa
      try {
        paint(await api("/api/lock/hello", { method: "PUT", body: { enabled: on } }));
        toast(on ? "Windows Hello ligado." : "Windows Hello desligado.");
      } catch (e) { toast(e.message, "error"); paint(st); }
    });
    if (st.hello) return; // dá para desligar mesmo se o leitor sumiu
    const h = await api("/api/lock/hello").catch((e) => ({ available: false, reason: e.message }));
    box.disabled = !h.available;
    if (!h.available && box.isConnected) $("#hello-note", panel).textContent = h.reason;
  };

  const pinField = (name, label, autofocus) => ({ name, label, type: "password", required: true, autofocus,
    placeholder: "4 a 8 números" });
  const editPin = async (mode) => {
    const fields = {
      set: [pinField("new_pin", "Novo PIN", true), pinField("confirm", "Repita o PIN")],
      change: [pinField("current_pin", "PIN atual", true), pinField("new_pin", "Novo PIN"), pinField("confirm", "Repita o novo PIN")],
      remove: [pinField("current_pin", "PIN atual", true)],
    }[mode];
    const st = await formDialog({
      title: { set: "Definir PIN", change: "Trocar PIN", remove: "Remover PIN" }[mode],
      submitLabel: { set: "Definir PIN", change: "Trocar PIN", remove: "Remover PIN" }[mode],
      fields,
      onSubmit: (v) => {
        if (mode !== "remove" && v.new_pin !== v.confirm) throw new Error("Os dois PINs não são iguais.");
        return api("/api/lock/pin", { method: "PUT", body: { new_pin: mode === "remove" ? "" : v.new_pin, current_pin: v.current_pin || "" } });
      },
    });
    if (st) {
      toast({ set: "PIN definido.", change: "PIN trocado.", remove: "PIN removido." }[mode]);
      paint(st);
    }
  };

  api("/api/lock").then(paint).catch((e) => { panel.innerHTML = `<p class="empty">${esc(e.message)}</p>`; });
}

// Senha do app: cifra o banco e os backups (SQLCipher). Esquecer a senha = perder os dados.
function setupPassword(panel, applyLockStatus) {
  const paint = (st) => {
    applyLockStatus(st);
    const buttons = !st.encryption_available ? ""
      : st.encrypted
        ? `<button class="btn" type="button" data-pw="remove">Remover senha</button>
           <button class="btn btn-primary" type="button" data-pw="change">Trocar senha</button>`
        : `<button class="btn btn-primary" type="button" data-pw="set">${icon("lock")}<span>Definir senha</span></button>`;
    panel.innerHTML = `
      <div class="panel-head"><h2>Senha do app</h2><div class="toolbar">${buttons}</div></div>
      <p class="muted small">${!st.encryption_available
        ? "A criptografia não está disponível nesta instalação."
        : st.encrypted
          ? "Seus dados e os backups estão criptografados. O app pede a senha toda vez que abre. "
            + "<strong>Ninguém consegue recuperar uma senha esquecida</strong>, nem o próprio app: os dados ficariam perdidos."
          : "Com uma senha, os dados e os backups ficam criptografados: quem copiar a pasta de dados, "
            + "o computador ou um pendrive de backup não consegue ler nada sem ela. O app pede a senha toda vez que abre."}</p>`;
    panel.querySelectorAll("[data-pw]").forEach((b) => b.addEventListener("click", () => edit(b.dataset.pw)));
  };

  const pw = (name, label, extra = {}) => ({ name, label, type: "password", required: true, ...extra });
  const edit = async (mode) => {
    const fields = {
      set: [pw("new_password", "Senha", { autofocus: true, minlength: 8, autocomplete: "new-password", placeholder: "No mínimo 8 caracteres" }),
        pw("confirm", "Repita a senha", { autocomplete: "new-password" }),
        { name: "ack", type: "checkbox", required: true,
          label: "Entendo que, se eu esquecer a senha, meus dados e backups não podem ser recuperados." }],
      change: [pw("current_password", "Senha atual", { autofocus: true }),
        pw("new_password", "Nova senha", { minlength: 8, autocomplete: "new-password", placeholder: "No mínimo 8 caracteres" }),
        pw("confirm", "Repita a nova senha", { autocomplete: "new-password" })],
      remove: [pw("current_password", "Senha atual", { autofocus: true })],
    }[mode];
    const intro = {
      set: "Escolha uma senha que você não vai esquecer e anote num lugar seguro, fora do computador. "
        + "Uma frase com algumas palavras é fácil de lembrar e difícil de adivinhar.",
      change: "Os backups que usam a senha atual passam a usar a nova.",
      remove: "Os dados e os backups voltam a ficar sem criptografia, e o app deixa de pedir a senha ao abrir.",
    }[mode];
    const label = { set: "Definir senha", change: "Trocar senha", remove: "Remover senha" }[mode];
    const st = await formDialog({
      title: label, intro, submitLabel: label, fields,
      onSubmit: (v) => {
        if (mode !== "remove" && v.new_password !== v.confirm) throw new Error("As duas senhas não são iguais.");
        return api("/api/lock/password", { method: "PUT", body: {
          new_password: mode === "remove" ? "" : v.new_password, current_password: v.current_password || "" } });
      },
    });
    if (!st) return;
    const n = st.backups_converted;
    const backups = n ? ` ${n === 1 ? "1 backup convertido" : `${n} backups convertidos`}.` : "";
    toast({ set: "Senha definida: dados criptografados.", change: "Senha trocada.", remove: "Senha removida." }[mode] + backups);
    paint(st);
  };

  api("/api/lock").then(paint).catch((e) => { panel.innerHTML = `<p class="empty">${esc(e.message)}</p>`; });
}

// Atualização automática: o app instalado procura a versão nova no GitHub ao abrir
const UPDATE_TEXT = {
  idle: "Ainda não procurou nesta abertura.",
  checking: "Procurando uma versão nova…",
  downloading: "Baixando a versão nova…",
  ready: "Versão nova baixada: ela é instalada quando você abrir o app de novo.",
  up_to_date: "Você está na versão mais recente.",
  error: "Não foi possível procurar agora (sem internet?). O app tenta de novo na próxima abertura.",
};

function setupUpdates(panel) {
  let timer = null;
  const paint = (u) => {
    clearTimeout(timer);
    const busy = u.status === "checking" || u.status === "downloading";
    panel.innerHTML = `
      <div class="panel-head"><h2>Atualizações</h2>
        <div class="toolbar">${u.supported ? `<button class="btn" type="button" data-check ${busy ? "disabled" : ""}>Procurar agora</button>` : ""}</div>
      </div>
      <div class="form-grid">
        <label class="check"><input type="checkbox" name="auto_update" ${u.enabled ? "checked" : ""} ${u.supported ? "" : "disabled"}>
          Atualizar automaticamente ao abrir o app</label>
      </div>
      <p class="muted small">Versão instalada: <strong>${esc(u.current)}</strong>.
        ${u.supported
          ? `${esc(u.status === "ready" ? `Versão ${u.version} baixada: ela é instalada quando você abrir o app de novo.` : UPDATE_TEXT[u.status] || "")}
             O app baixa a versão nova do GitHub em segundo plano e confere o arquivo antes de instalar; seus dados não são tocados.`
          : "A atualização automática só funciona no app instalado (rodando pelo código-fonte, use o git)."}</p>`;
    $("input[name=auto_update]", panel).addEventListener("change", async (e) => {
      try { paint(await api("/api/settings/auto-update", { method: "PUT", body: { enabled: e.target.checked } })); toast("Ajuste salvo."); }
      catch (err) { toast(err.message, "error"); }
    });
    const btn = $("[data-check]", panel);
    if (btn) btn.addEventListener("click", async () => {
      try { paint(await api("/api/update/check", { method: "POST" })); } catch (err) { toast(err.message, "error"); }
    });
    // Enquanto procura ou baixa, atualiza o texto sozinho (só com o painel na tela)
    if (busy) timer = setTimeout(() => { if (panel.isConnected) api("/api/update").then(paint).catch(() => {}); }, 3000);
  };
  api("/api/update").then(paint).catch((e) => { panel.innerHTML = `<p class="empty">${esc(e.message)}</p>`; });
}

export async function render(root, _params, { refreshStatus, applyLockStatus }) {
  root.innerHTML = `<h1 class="page-title">Ajustes</h1><p class="muted">Carregando…</p>`;
  let s, models;
  try {
    [s, models] = await Promise.all([api("/api/settings"), api("/api/settings/ollama-models")]);
  } catch (e) {
    root.innerHTML = `<h1 class="page-title">Ajustes</h1><p class="empty">${esc(e.message)}</p>`;
    return;
  }

  root.innerHTML = `
    <h1 class="page-title">Ajustes</h1>
    <form id="settings" class="settings">
      <article class="panel">
        <h2>Inteligência artificial</h2>
        <div class="form-grid">
          <div id="model-field"></div>
          <label class="field"><span>Endereço do Ollama</span><input name="endpoint" value="${esc(s.endpoint)}"></label>
          <label class="field"><span>Criatividade (temperatura): <output id="temp-out">${s.temperature}</output></span>
            <input name="temperature" type="range" min="0" max="1.5" step="0.1" value="${s.temperature}"></label>
        </div>
        <p class="muted small">A IA roda no seu computador pelo Ollama: nada sai dele e não custa nada.
          Modelos menores usam menos memória, mas podem errar mais.</p>
      </article>
      <article class="panel">
        <h2>Mercado</h2>
        <label class="field narrow"><span>Bolsa padrão para tickers ambíguos</span>
          <select name="default_exchange">${["B3", "NYSE"].map((v) => `<option ${v === s.default_exchange ? "selected" : ""}>${v}</option>`).join("")}</select></label>
      </article>
      <div class="toolbar"><button class="btn btn-primary" type="submit">Salvar ajustes</button></div>
    </form>
    <article class="panel" id="lock-panel"></article>
    <article class="panel" id="password-panel"></article>
    <article class="panel" id="background-panel"></article>
    <article class="panel" id="update-panel"></article>
    <article class="panel">
      <div class="panel-head"><h2>Backup</h2>
        <div class="toolbar">
          <button class="btn" type="button" id="backup-folder">Abrir pasta</button>
          <label class="btn" for="restore-input">${icon("upload")}<span>Restaurar de um arquivo</span></label>
          <input id="restore-input" type="file" accept=".db" hidden>
          <button class="btn btn-primary" type="button" id="backup-now">Fazer backup agora</button>
        </div>
      </div>
      <p class="muted small">O app faz uma cópia automática por semana e guarda as 8 mais recentes. Para se proteger
        de perder o computador, copie a pasta de backups para um pendrive ou para a nuvem.</p>
      <div id="backup-list"><p class="empty">Carregando…</p></div>
    </article>
    <article class="panel">
      <h2>Sistema</h2>
      <dl class="stats">
        <div><dt>Versão</dt><dd>${esc(s.system.version)}</dd></div>
        <div><dt>Banco de dados</dt><dd>${s.system.database_ok ? "Funcionando" : "Com problema"}</dd></div>
        <div class="span-2"><dt>Pasta dos seus dados</dt><dd class="mono">${esc(s.system.data_dir)}</dd></div>
      </dl>
    </article>`;

  const form = $("#settings", root);
  // Lista os modelos instalados no Ollama com o tamanho (quanto menor, menos memória);
  // com o Ollama fechado, um campo de texto
  const current = models.some((m) => m.name === s.model) ? s.model : models[0]?.name;
  $("#model-field", form).innerHTML = models.length
    ? `<label class="field"><span>Modelo</span><select name="model">${models.map((m) =>
      `<option value="${esc(m.name)}" ${m.name === current ? "selected" : ""}>${esc(m.name)} (${m.size_gb.toLocaleString("pt-BR")} GB)</option>`).join("")}</select></label>`
    : `<label class="field"><span>Modelo</span><input name="model" required value="${esc(s.model)}" placeholder="qwen2.5:3b"></label>`;
  $("input[name=temperature]", form).addEventListener("input", (e) => { $("#temp-out", form).textContent = e.target.value; });

  setupLock($("#lock-panel", root), applyLockStatus);
  setupPassword($("#password-panel", root), applyLockStatus);
  setupBackground($("#background-panel", root));
  setupUpdates($("#update-panel", root));
  setupBackups(root);

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const v = Object.fromEntries(new FormData(form).entries());
    const body = {
      model: v.model,
      temperature: Number(v.temperature),
      endpoint: v.endpoint || s.endpoint,
      default_exchange: v.default_exchange,
    };
    try {
      s = { ...s, ...(await api("/api/settings", { method: "PUT", body })) };
      toast("Ajustes salvos.");
      refreshStatus();
    } catch (err) {
      toast(err.message, "error");
    }
  });
}
