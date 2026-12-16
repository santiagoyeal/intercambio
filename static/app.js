(() => {
  "use strict";

  const CLIENT_ID_KEY = "intercambio.clientId";

  const els = {
    joinView: document.getElementById("joinView"),
    mainView: document.getElementById("mainView"),
    joinForm: document.getElementById("joinForm"),
    joinInput: document.getElementById("joinInput"),
    addForm: document.getElementById("addForm"),
    addInput: document.getElementById("addInput"),
    participants: document.getElementById("participants"),
    participantCount: document.getElementById("participantCount"),
    hint: document.getElementById("hint"),
    reshuffleBtn: document.getElementById("reshuffleBtn"),
    releaseBtn: document.getElementById("releaseBtn"),
    resetBtn: document.getElementById("resetBtn"),
    leaveBtn: document.getElementById("leaveBtn"),
    revealModal: document.getElementById("revealModal"),
    revealName: document.getElementById("revealName"),
    revealClose: document.getElementById("revealClose"),
    infoModal: document.getElementById("infoModal"),
    infoName: document.getElementById("infoName"),
    infoClose: document.getElementById("infoClose"),
    seenModal: document.getElementById("seenModal"),
    seenAgain: document.getElementById("seenAgain"),
    seenClose: document.getElementById("seenClose"),
    claimable: document.getElementById("claimable"),
    claimChips: document.getElementById("claimChips"),
    noClaimHint: document.getElementById("noClaimHint"),
    joinProgress: document.getElementById("joinProgress"),
    mainProgress: document.getElementById("mainProgress"),
    myAssignment: document.getElementById("myAssignment"),
    toasts: document.getElementById("toasts"),
    connBadge: document.getElementById("connBadge"),
  };

  const clientId = getClientId();
  let ws = null;
  let state = { participants: [], assignmentsReady: false, you: null };
  let reconnectTimer = null;
  let autoRevealPending = false;

  // ---------- identidad ----------

  function getClientId() {
    let id = sessionStorage.getItem(CLIENT_ID_KEY);
    if (!id) {
      id =
        typeof crypto.randomUUID === "function"
          ? crypto.randomUUID()
          : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
      sessionStorage.setItem(CLIENT_ID_KEY, id);
    }
    return id;
  }

  // ---------- websocket ----------

  function connect() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(
      `${proto}://${location.host}/ws?clientId=${encodeURIComponent(clientId)}`
    );

    ws.onopen = () => els.connBadge.classList.add("hidden");

    ws.onmessage = (event) => {
      let msg;
      try {
        msg = JSON.parse(event.data);
      } catch {
        return;
      }
      if (msg.t === "state") {
        state = msg;
        render();
      } else if (msg.t === "joined") {
        toast(`¡Hola, ${msg.participant.name}!`);
      } else if (msg.t === "error") {
        toast(msg.message, true);
      }
    };

    ws.onclose = () => {
      els.connBadge.classList.remove("hidden");
      clearTimeout(reconnectTimer);
      reconnectTimer = setTimeout(connect, 1500);
    };
  }

  function send(payload) {
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ clientId, ...payload }));
      return true;
    }
    toast("Sin conexión con el servidor.", true);
    return false;
  }

  // ---------- render ----------

  function render() {
    const { participants, you, assignmentsReady } = state;

    els.participantCount.textContent = participants.length;
    renderChips(participants, you);
    renderClaimable(participants);
    els.joinForm.classList.toggle("hidden", participants.length > 0);
    els.hint.textContent = hintFor(participants.length, assignmentsReady);

    const joinedCount = participants.filter((p) => p.is_self === true).length;
    const revealedCount = participants.filter((p) => p.revealed).length;
    els.joinProgress.textContent = participants.length
      ? `${joinedCount} de ${participants.length} ${participants.length === 1 ? "persona ya entró" : "personas ya entraron"}`
      : "";
    els.mainProgress.textContent = participants.length
      ? `${revealedCount} de ${participants.length} ya ${participants.length === 1 ? "reveló" : "revelaron"} su nombre`
      : "";
    if (you && you.revealed && you.recipient) {
      els.myAssignment.textContent = `Le darás tu regalo a ${you.recipient.name}`;
      els.myAssignment.classList.remove("hidden");
    } else {
      els.myAssignment.classList.add("hidden");
    }

    const joined = Boolean(you);
    els.joinView.classList.toggle("hidden", joined);
    els.mainView.classList.toggle("hidden", !joined);
    if (joined) els.addInput.value = "";
    maybeAutoReveal();
  }

  function maybeAutoReveal() {
    if (!autoRevealPending || !state.you) return;
    const recipient = state.you.recipient;
    if (!recipient || state.you.revealed) return;
    autoRevealPending = false;
    els.revealName.textContent = recipient.name;
    openModal(els.revealModal);
    send({ t: "reveal", participantId: state.you.id });
  }

  function hintFor(count, ready) {
    if (count === 0) return "Agrega el primer participante para empezar.";
    if (count === 1) return "Se necesita al menos una persona más para sortear.";
    if (!ready) return "El sorteo se genera automáticamente.";
    return "Toca tu nombre para descubrir a quién le darás tu regalo.";
  }

  function renderChips(participants, you) {
    els.participants.textContent = "";
    participants.forEach((p, index) => {
      const chip = document.createElement("button");
      chip.type = "button";
      const isMe = you && p.id === you.id;
      chip.className =
        "chip" +
        (isMe ? " me" : "") +
        (p.is_self === false ? " managed" : "") +
        (p.revealed ? " seen" : "");
      chip.style.animationDelay = `${index * 40}ms`;
      chip.textContent = p.name;
      chip.title = isMe
        ? you.revealed
          ? "Tú — ya viste tu asignación"
          : "Tú — toca para ver tu asignación"
        : p.is_self === false
          ? `${p.name} (agregado por su organizador)`
          : p.name;
      chip.addEventListener("click", () => onChipClick(p));

      if (p.revealed) {
        const badge = document.createElement("span");
        badge.className = "seen-badge";
        badge.title = "Ya vio su asignación";
        badge.innerHTML =
          '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg>';
        chip.appendChild(badge);
      }

      const remove = document.createElement("span");
      remove.className = "remove";
      remove.textContent = "×";
      remove.title = `Quitar a ${p.name} (toca dos veces)`;
      remove.addEventListener("click", (e) => {
        e.stopPropagation();
        if (remove.dataset.armed) {
          clearTimeout(remove._armTimer);
          delete remove.dataset.armed;
          remove.textContent = "×";
          send({ t: "remove", participantId: p.id });
          return;
        }
        remove.dataset.armed = "1";
        remove.textContent = "?";
        remove._armTimer = setTimeout(() => {
          delete remove.dataset.armed;
          remove.textContent = "×";
        }, 2000);
      });
      chip.appendChild(remove);

      els.participants.appendChild(chip);
    });
  }

  function renderClaimable(participants) {
    const open = participants.filter((p) => p.is_self === false);
    els.claimable.classList.toggle("hidden", participants.length === 0);
    els.noClaimHint.classList.toggle(
      "hidden",
      participants.length === 0 || open.length > 0
    );
    els.claimChips.textContent = "";
    participants.forEach((p, index) => {
      const taken = p.is_self === true;
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "chip chip-claim" + (taken ? " chip-taken" : "");
      chip.disabled = taken;
      chip.style.animationDelay = `${index * 40}ms`;
      chip.textContent = p.name;
      if (!taken) {
        chip.title = `Unirme como ${p.name}`;
        chip.addEventListener("click", () => {
          if (send({ t: "join", name: p.name })) {
            autoRevealPending = true;
            toast(`Uniéndote como ${p.name}…`);
          }
        });
      }
      els.claimChips.appendChild(chip);
    });
  }

  function onChipClick(p) {
    const mine = state.you && p.id === state.you.id;
    if (!mine) {
      els.infoName.textContent = p.name;
      openModal(els.infoModal);
      return;
    }
    const recipient = state.you.recipient;
    if (!recipient) {
      toast("El sorteo aún no está listo.", true);
      return;
    }
    if (state.you.revealed) {
      openModal(els.seenModal);
      return;
    }
    els.revealName.textContent = recipient.name;
    openModal(els.revealModal);
    send({ t: "reveal", participantId: state.you.id });
  }

  // ---------- modales ----------

  function openModal(modal) {
    modal.classList.remove("hidden");
  }

  function closeModal(modal) {
    modal.classList.add("hidden");
  }

  function bindModal(modal, closeBtn) {
    closeBtn.addEventListener("click", () => closeModal(modal));
    modal.addEventListener("click", (e) => {
      if (e.target === modal) closeModal(modal);
    });
  }

  bindModal(els.revealModal, els.revealClose);
  bindModal(els.infoModal, els.infoClose);
  bindModal(els.seenModal, els.seenClose);

  els.seenAgain.addEventListener("click", () => {
    closeModal(els.seenModal);
    if (state.you && state.you.recipient) {
      els.revealName.textContent = state.you.recipient.name;
      openModal(els.revealModal);
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeModal(els.revealModal);
      closeModal(els.infoModal);
      closeModal(els.seenModal);
    }
  });

  // ---------- acciones ----------

  function cleanName(value) {
    return value.trim().replace(/\s+/g, " ");
  }

  function isDuplicate(name) {
    const folded = name.toLowerCase();
    return state.participants.some((p) => p.name.toLowerCase() === folded);
  }

  els.joinForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const name = cleanName(els.joinInput.value);
    if (!name) return;
    if (isDuplicate(name)) {
      toast("Ese nombre ya está en el intercambio.", true);
      return;
    }
    if (send({ t: "join", name })) {
      autoRevealPending = true;
      els.joinInput.value = "";
    }
  });

  els.addForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const name = cleanName(els.addInput.value);
    if (!name) return;
    if (isDuplicate(name)) {
      toast("Ese nombre ya está en el intercambio.", true);
      return;
    }
    if (send({ t: "add", name })) els.addInput.value = "";
  });

  els.reshuffleBtn.addEventListener("click", () => send({ t: "reshuffle" }));
  els.leaveBtn.addEventListener("click", () => send({ t: "leave" }));

  function armButton(btn, armedText, action) {
    const label = btn.innerHTML;
    btn.addEventListener("click", () => {
      if (btn.dataset.armed) {
        clearTimeout(btn._armTimer);
        delete btn.dataset.armed;
        btn.innerHTML = label;
        action();
        return;
      }
      btn.dataset.armed = "1";
      btn.textContent = armedText;
      btn._armTimer = setTimeout(() => {
        delete btn.dataset.armed;
        btn.innerHTML = label;
      }, 3500);
    });
  }

  armButton(els.releaseBtn, "¿Liberar nombres?", () =>
    send({ t: "release" })
  );
  armButton(els.resetBtn, "¿Seguro? Pulsa otra vez", () =>
    send({ t: "reset" })
  );

  // ---------- utilidades ----------

  function toast(message, isError = false) {
    const el = document.createElement("div");
    el.className = "toast" + (isError ? " error" : "");
    el.textContent = message;
    els.toasts.appendChild(el);
    setTimeout(() => el.remove(), 3800);
  }

  // ---------- decoración navideña ----------

  function initDecor() {
    const snow = document.getElementById("snow");
    if (snow) {
      for (let i = 0; i < 70; i++) {
        const flake = document.createElement("span");
        const size = 2 + Math.random() * 4;
        flake.className = "snowflake";
        flake.style.width = `${size}px`;
        flake.style.height = `${size}px`;
        flake.style.left = `${Math.random() * 100}vw`;
        flake.style.opacity = `${0.35 + Math.random() * 0.55}`;
        flake.style.animationDuration = `${8 + Math.random() * 10}s`;
        flake.style.animationDelay = `${-Math.random() * 18}s`;
        snow.appendChild(flake);
      }
    }

    const lights = document.getElementById("lights");
    if (lights) {
      const colors = ["#ff5a5f", "#ffd166", "#3ddc84", "#6cb6ff"];
      const count = 16;
      for (let i = 0; i < count; i++) {
        const bulb = document.createElement("i");
        const color = colors[i % colors.length];
        bulb.style.left = `${4 + (i * 92) / (count - 1)}%`;
        bulb.style.background = color;
        bulb.style.color = color;
        bulb.style.animationDelay = `${i * 0.3}s`;
        lights.appendChild(bulb);
      }
    }
  }

  initDecor();
  connect();
})();
