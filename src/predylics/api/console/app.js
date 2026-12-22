(() => {
  "use strict";

  // Keep CSRF token exclusively in closure memory (never browser Web Storage).
  let csrfToken = null;
  let currentDoctor = null;
  let currentSection = "patients";
  const state = {
    patients: [],
    prescriptions: [],
    deliveries: [],
    audit: [],
    config: null,
  };

  const SECTION_META = {
    patients: {
      title: "Patients",
      subtitle: "Enregistrement et gestion de l'identité WhatsApp patient",
    },
    ordonnances: {
      title: "Ordonnances",
      subtitle: "Téléversement PDF privé, empreinte SHA-256 et association patient",
    },
    autorisations: {
      title: "Autorisations",
      subtitle: "Validation explicite, révocation immédiate et remplacement d'ordonnances",
    },
    configuration: {
      title: "Configuration",
      subtitle: "Contact médecin, Meta WhatsApp Business Phone Number ID et état du service",
    },
    historique: {
      title: "Historique & traçabilité",
      subtitle: "Statuts d'envoi, suppression des doublons, réconciliation UNKNOWN et journal d'audit",
    },
  };

  const $ = (id) => document.getElementById(id);

  function showToast(message, variant = "ok") {
    const region = $("toast-region");
    const node = document.createElement("div");
    node.className = `toast toast-${variant}`;
    node.textContent = message;
    region.appendChild(node);
    window.setTimeout(() => node.remove(), 4200);
  }

  function formatDate(iso) {
    if (!iso) return "—";
    try {
      return new Date(iso).toLocaleString("fr-FR");
    } catch {
      return iso;
    }
  }

  function shortId(value) {
    if (!value) return "—";
    return value.length > 14 ? `${value.slice(0, 8)}…${value.slice(-4)}` : value;
  }

  function statusBadge(value) {
    const span = document.createElement("span");
    const raw = value || "neutral";
    const key = String(raw).toLowerCase();
    span.className = `status-badge status-${key}`;
    span.textContent = raw;
    return span;
  }

  function textCell(value, className = "") {
    const td = document.createElement("td");
    if (className) td.className = className;
    td.textContent = value ?? "—";
    return td;
  }

  function clearNode(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  async function apiFetch(path, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const headers = new Headers(options.headers || {});
    if (!["GET", "HEAD", "OPTIONS"].includes(method) && csrfToken) {
      headers.set("X-CSRF-Token", csrfToken);
    }
    const resp = await fetch(path, {
      ...options,
      method,
      headers,
      credentials: "same-origin",
    });
    if (resp.status === 401 && path !== "/api/medical/session/login" && path !== "/api/medical/session/me") {
      enterLoginView("Session expirée ou révoquée. Veuillez vous reconnecter.");
      throw new Error("unauthorized");
    }
    let body = null;
    const ct = resp.headers.get("content-type") || "";
    if (ct.includes("application/json")) {
      body = await resp.json();
    }
    if (!resp.ok) {
      const detail = body && body.detail ? String(body.detail) : `HTTP ${resp.status}`;
      throw new Error(detail);
    }
    return body;
  }

  function enterLoginView(errorMessage = "") {
    csrfToken = null;
    currentDoctor = null;
    $("app-view").classList.add("hidden");
    $("login-view").classList.remove("hidden");
    const err = $("login-error");
    if (errorMessage) {
      err.textContent = errorMessage;
      err.classList.remove("hidden");
    } else {
      err.classList.add("hidden");
      err.textContent = "";
    }
  }

  function enterAppView(sessionData) {
    csrfToken = sessionData.csrf_token;
    currentDoctor = sessionData.doctor;
    $("doctor-name").textContent = currentDoctor.display_name;
    $("doctor-username").textContent = `@${currentDoctor.username}`;
    $("login-view").classList.add("hidden");
    $("app-view").classList.remove("hidden");
  }

  function switchSection(section) {
    currentSection = section;
    const meta = SECTION_META[section];
    $("section-title").textContent = meta.title;
    $("section-subtitle").textContent = meta.subtitle;
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.section === section);
    });
    document.querySelectorAll(".panel-section").forEach((panel) => {
      panel.classList.toggle("hidden", panel.id !== `section-${section}`);
    });
  }

  function openActionDialog({ title, description, fields, confirmLabel, onSubmit }) {
    const dialog = $("action-dialog");
    const form = $("action-dialog-form");
    const container = $("dialog-fields");
    $("dialog-title").textContent = title;
    $("dialog-description").textContent = description;
    $("dialog-confirm-btn").textContent = confirmLabel || "Confirmer";
    clearNode(container);

    const inputs = {};
    fields.forEach((f) => {
      if (f.type === "checkbox") {
        const label = document.createElement("label");
        label.className = "checkbox-field";
        const cb = document.createElement("input");
        cb.type = "checkbox";
        cb.checked = Boolean(f.defaultValue);
        const span = document.createElement("span");
        span.textContent = f.label;
        label.append(cb, span);
        container.appendChild(label);
        inputs[f.name] = cb;
      } else if (f.type === "select") {
        const label = document.createElement("label");
        label.className = "field";
        const span = document.createElement("span");
        span.textContent = f.label;
        const sel = document.createElement("select");
        sel.required = Boolean(f.required);
        f.options.forEach((opt) => {
          const o = document.createElement("option");
          o.value = opt.value;
          o.textContent = opt.label;
          sel.appendChild(o);
        });
        label.append(span, sel);
        container.appendChild(label);
        inputs[f.name] = sel;
      } else {
        const label = document.createElement("label");
        label.className = "field";
        const span = document.createElement("span");
        span.textContent = f.label;
        const inp = document.createElement("input");
        inp.type = f.type || "text";
        inp.required = Boolean(f.required);
        if (f.placeholder) inp.placeholder = f.placeholder;
        if (f.maxLength) inp.maxLength = f.maxLength;
        label.append(span, inp);
        container.appendChild(label);
        inputs[f.name] = inp;
      }
    });

    form.onsubmit = async (evt) => {
      evt.preventDefault();
      const values = {};
      Object.entries(inputs).forEach(([k, el]) => {
        values[k] = el.type === "checkbox" ? el.checked : el.value.trim();
      });
      try {
        await onSubmit(values);
        dialog.close();
      } catch (err) {
        showToast(`Erreur : ${err.message}`, "error");
      }
    };
    dialog.showModal();
  }

  function patientKeyMap() {
    const map = new Map();
    state.patients.forEach((p) => map.set(p.patient_id, p.patient_key));
    return map;
  }

  function renderPatients() {
    const tbody = $("patients-tbody");
    clearNode(tbody);
    $("count-patients").textContent = String(state.patients.length);

    // Populate dropdowns
    ["patient-update-select", "upload-patient-select"].forEach((id) => {
      const sel = $(id);
      const prev = sel.value;
      clearNode(sel);
      if (state.patients.length === 0) {
        const opt = document.createElement("option");
        opt.value = "";
        opt.textContent = "Aucun patient enregistré";
        sel.appendChild(opt);
      } else {
        state.patients.forEach((p) => {
          const opt = document.createElement("option");
          opt.value = p.patient_id;
          opt.textContent = `${p.patient_key} — ${p.whatsapp_e164 || "révoqué"}`;
          sel.appendChild(opt);
        });
        if (prev) sel.value = prev;
      }
    });

    if (state.patients.length === 0) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 6;
      td.className = "muted";
      td.textContent = "Aucun patient enregistré pour le moment.";
      tr.appendChild(td);
      tbody.appendChild(tr);
      return;
    }

    state.patients.forEach((p) => {
      const tr = document.createElement("tr");
      tr.appendChild(textCell(p.patient_key, "mono"));
      tr.appendChild(textCell(p.whatsapp_e164 || "—", "mono"));
      tr.appendChild(textCell(p.business_id || "—", "mono"));

      const statusTd = document.createElement("td");
      statusTd.appendChild(statusBadge(p.active ? "active" : "revoked"));
      tr.appendChild(statusTd);

      tr.appendChild(textCell(formatDate(p.created_at), "small"));

      const actionTd = document.createElement("td");
      if (p.active) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn-danger btn-sm";
        btn.textContent = "Révoquer l'inscription";
        btn.addEventListener("click", () => {
          openActionDialog({
            title: `Révoquer l'inscription de ${p.patient_key}`,
            description: "Le patient ne pourra plus recevoir d'ordonnance automatique tant qu'il n'est pas réinscrit.",
            confirmLabel: "Révoquer",
            fields: [
              {
                name: "reason",
                label: "Motif de révocation",
                required: true,
                placeholder: "Demande patient ou numéro invalide",
                maxLength: 256,
              },
            ],
            onSubmit: async ({ reason }) => {
              await apiFetch(`/api/medical/patients/${p.patient_id}/registration/revoke`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ reason }),
              });
              showToast(`Inscription de ${p.patient_key} révoquée.`);
              await refreshAll();
            },
          });
        });
        actionTd.appendChild(btn);
      } else {
        actionTd.textContent = "—";
      }
      tr.appendChild(actionTd);
      tbody.appendChild(tr);
    });
  }

  function renderPrescriptions() {
    const tbody = $("prescriptions-tbody");
    clearNode(tbody);
    $("count-prescriptions").textContent = String(state.prescriptions.length);

    if (state.prescriptions.length === 0) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 6;
      td.className = "muted";
      td.textContent = "Aucune ordonnance déposée dans le coffre privé.";
      tr.appendChild(td);
      tbody.appendChild(tr);
      return;
    }

    state.prescriptions.forEach((p) => {
      const tr = document.createElement("tr");
      tr.appendChild(textCell(p.patient_key, "mono"));
      tr.appendChild(textCell(`v${p.version}`, "mono"));
      tr.appendChild(textCell(shortId(p.sha256), "mono"));
      tr.appendChild(textCell(p.byte_size ? `${(p.byte_size / 1024).toFixed(1)} Ko` : "—", "mono"));
      const st = document.createElement("td");
      st.appendChild(statusBadge(p.authorization_status || "neutral"));
      tr.appendChild(st);
      tr.appendChild(textCell(formatDate(p.created_at), "small"));
      tbody.appendChild(tr);
    });
  }

  function renderAuthorizations() {
    const tbody = $("authorizations-tbody");
    clearNode(tbody);
    const filter = $("auth-status-filter").value;
    const pendingCount = state.prescriptions.filter((p) => p.authorization_status === "pending").length;
    $("count-pending").textContent = String(pendingCount);

    const rows = state.prescriptions.filter((p) => !filter || p.authorization_status === filter);
    if (rows.length === 0) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 6;
      td.className = "muted";
      td.textContent = "Aucune autorisation pour ce filtre.";
      tr.appendChild(td);
      tbody.appendChild(tr);
      return;
    }

    rows.forEach((p) => {
      const tr = document.createElement("tr");
      tr.appendChild(textCell(p.patient_key, "mono"));
      tr.appendChild(textCell(`v${p.version} (${shortId(p.sha256)})`, "mono"));

      const st = document.createElement("td");
      st.appendChild(statusBadge(p.authorization_status || "neutral"));
      tr.appendChild(st);

      tr.appendChild(textCell(formatDate(p.authorized_at), "small"));
      const revText = p.revocation_reason
        ? `${formatDate(p.revoked_at)} — ${p.revocation_reason}`
        : p.revoked_at
          ? formatDate(p.revoked_at)
          : "—";
      tr.appendChild(textCell(revText, "small"));

      const act = document.createElement("td");
      const wrap = document.createElement("div");
      wrap.className = "btn-row";

      if (p.authorization_id && p.authorization_status === "pending") {
        const approveBtn = document.createElement("button");
        approveBtn.type = "button";
        approveBtn.className = "btn btn-primary btn-sm";
        approveBtn.textContent = "Autoriser";
        approveBtn.addEventListener("click", () => {
          openActionDialog({
            title: `Autoriser l'ordonnance v${p.version} (${p.patient_key})`,
            description: "L'envoi automatique sera permis uniquement pour ce patient après vérification du bilan.",
            confirmLabel: "Autoriser l'envoi",
            fields: [
              {
                name: "supersede_existing",
                type: "checkbox",
                label: "Remplacer toute autorisation active précédente pour ce patient",
                defaultValue: true,
              },
            ],
            onSubmit: async ({ supersede_existing }) => {
              await apiFetch(`/api/medical/authorizations/${p.authorization_id}/authorize`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ supersede_existing }),
              });
              showToast(`Ordonnance v${p.version} autorisée pour ${p.patient_key}.`);
              await refreshAll();
            },
          });
        });
        wrap.appendChild(approveBtn);
      }

      if (p.authorization_id && ["pending", "authorized"].includes(p.authorization_status || "")) {
        const revokeBtn = document.createElement("button");
        revokeBtn.type = "button";
        revokeBtn.className = "btn btn-danger btn-sm";
        revokeBtn.textContent = "Révoquer";
        revokeBtn.addEventListener("click", () => {
          openActionDialog({
            title: `Révoquer l'ordonnance v${p.version} (${p.patient_key})`,
            description: "Bloque immédiatement tout envoi, y compris si une tâche d'envoi est déjà en attente.",
            confirmLabel: "Révoquer",
            fields: [
              {
                name: "reason",
                label: "Motif de révocation",
                required: true,
                placeholder: "Correction de posologie / annulation médicale",
                maxLength: 256,
              },
            ],
            onSubmit: async ({ reason }) => {
              await apiFetch(`/api/medical/authorizations/${p.authorization_id}/revoke`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ reason }),
              });
              showToast(`Autorisation révoquée pour ${p.patient_key}.`);
              await refreshAll();
            },
          });
        });
        wrap.appendChild(revokeBtn);
      }

      if (wrap.childNodes.length === 0) {
        act.textContent = "—";
      } else {
        act.appendChild(wrap);
      }
      tr.appendChild(act);
      tbody.appendChild(tr);
    });
  }

  function renderConfig() {
    const cfg = state.config;
    if (!cfg) return;
    $("config-doctor-contact").textContent = cfg.doctor_contact_e164 || "Non défini";
    $("doctor-contact-input").value = cfg.doctor_contact_e164 || "";
    $("config-business-id").textContent = cfg.business_id || "—";
    $("config-version").textContent = cfg.version != null ? `v${cfg.version}` : "Défaut env";
    $("config-storage-backend").textContent = cfg.storage_backend || "local";
    $("config-api-version").textContent = cfg.whatsapp_api_version || "v22.0";
    $("config-token-status").textContent = cfg.whatsapp_access_token_configured
      ? "Configuré (masqué)"
      : "Non configuré";
  }

  function renderDeliveries() {
    const tbody = $("deliveries-tbody");
    clearNode(tbody);
    const pMap = patientKeyMap();
    const filter = $("delivery-status-filter").value;
    const unknownCount = state.deliveries.filter((d) => d.status === "UNKNOWN").length;
    const badge = $("count-unknown");
    badge.textContent = String(unknownCount);
    badge.classList.toggle("hidden", unknownCount === 0);

    const rows = state.deliveries.filter((d) => !filter || d.status === filter);
    if (rows.length === 0) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 8;
      td.className = "muted";
      td.textContent = "Aucun envoi enregistré pour ce filtre.";
      tr.appendChild(td);
      tbody.appendChild(tr);
      return;
    }

    rows.forEach((d) => {
      const tr = document.createElement("tr");
      tr.appendChild(textCell(shortId(d.delivery_id), "mono"));
      tr.appendChild(textCell(pMap.get(d.patient_id) || shortId(d.patient_id), "mono"));

      const st = document.createElement("td");
      st.appendChild(statusBadge(d.status));
      tr.appendChild(st);

      tr.appendChild(textCell(String(d.attempts), "mono"));
      tr.appendChild(textCell(shortId(d.provider_message_id), "mono"));
      const note = d.reconciliation_outcome
        ? `Réconcilié : ${d.reconciliation_outcome}`
        : d.failure_reason || "—";
      tr.appendChild(textCell(note, "small"));
      tr.appendChild(textCell(formatDate(d.sent_at || d.created_at), "small"));

      const act = document.createElement("td");
      if (d.status === "UNKNOWN") {
        const recBtn = document.createElement("button");
        recBtn.type = "button";
        recBtn.className = "btn btn-primary btn-sm";
        recBtn.textContent = "Réconcilier";
        recBtn.addEventListener("click", () => {
          openActionDialog({
            title: `Réconcilier l'envoi UNKNOWN (${shortId(d.delivery_id)})`,
            description: "Confirmez après vérification dans Meta WhatsApp Manager si l'ordonnance a été livrée ou non.",
            confirmLabel: "Enregistrer la réconciliation",
            fields: [
              {
                name: "outcome",
                type: "select",
                label: "Issue constatée",
                required: true,
                options: [
                  { value: "confirmed_sent", label: "confirmed_sent — Reçue par le patient (passe en SENT)" },
                  { value: "confirmed_not_sent", label: "confirmed_not_sent — Non transmise (passe en FAILED)" },
                ],
              },
              {
                name: "provider_message_id",
                label: "Provider Message ID (optionnel)",
                placeholder: "wamid.HBg...",
                maxLength: 256,
              },
              {
                name: "note",
                label: "Note d'audit",
                placeholder: "Vérifié sur le tableau de bord Meta",
                maxLength: 256,
              },
            ],
            onSubmit: async ({ outcome, provider_message_id, note }) => {
              await apiFetch(`/api/medical/deliveries/${d.delivery_id}/reconcile`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  outcome,
                  provider_message_id: provider_message_id || null,
                  note: note || null,
                }),
              });
              showToast(`Envoi ${shortId(d.delivery_id)} réconcilié (${outcome}).`);
              await refreshAll();
            },
          });
        });
        act.appendChild(recBtn);
      } else {
        act.textContent = "—";
      }
      tr.appendChild(act);
      tbody.appendChild(tr);
    });
  }

  function renderAudit() {
    const tbody = $("audit-tbody");
    clearNode(tbody);
    const filter = $("audit-action-filter").value;
    const rows = state.audit.filter((a) => !filter || a.action === filter);

    if (rows.length === 0) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 6;
      td.className = "muted";
      td.textContent = "Aucun événement d'audit pour ce filtre.";
      tr.appendChild(td);
      tbody.appendChild(tr);
      return;
    }

    rows.forEach((a) => {
      const tr = document.createElement("tr");
      tr.appendChild(textCell(formatDate(a.created_at), "small"));
      tr.appendChild(textCell(a.actor_role, "mono"));
      tr.appendChild(textCell(a.action, "mono"));
      const outTd = document.createElement("td");
      outTd.appendChild(statusBadge(a.outcome));
      tr.appendChild(outTd);
      tr.appendChild(textCell(a.reason_code || "—", "mono"));
      tr.appendChild(textCell(shortId(a.correlation_id), "mono"));
      tbody.appendChild(tr);
    });
  }

  async function refreshAll() {
    const [patients, prescriptions, deliveries, audit, config] = await Promise.all([
      apiFetch("/api/medical/patients"),
      apiFetch("/api/medical/prescriptions"),
      apiFetch("/api/medical/deliveries"),
      apiFetch("/api/medical/audit?limit=150"),
      apiFetch("/api/medical/config").catch(() => null),
    ]);
    state.patients = patients;
    state.prescriptions = prescriptions;
    state.deliveries = deliveries;
    state.audit = audit;
    state.config = config;
    renderPatients();
    renderPrescriptions();
    renderAuthorizations();
    renderConfig();
    renderDeliveries();
    renderAudit();
  }

  function bindEvents() {
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.addEventListener("click", () => switchSection(btn.dataset.section));
    });

    $("dialog-cancel-btn").addEventListener("click", () => $("action-dialog").close());
    $("refresh-all-btn").addEventListener("click", async () => {
      try {
        await refreshAll();
        showToast("Données actualisées.");
      } catch (err) {
        if (err.message !== "unauthorized") showToast(`Erreur : ${err.message}`, "error");
      }
    });

    $("login-form").addEventListener("submit", async (evt) => {
      evt.preventDefault();
      const input = $("doctor-token-input");
      const token = input.value.trim();
      if (!token) return;
      try {
        const data = await apiFetch("/api/medical/session/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ token }),
        });
        input.value = "";
        enterAppView(data);
        switchSection(currentSection);
        await refreshAll();
        showToast("Session médecin ouverte.");
      } catch (err) {
        enterLoginView(`Authentification refusée : ${err.message}`);
      }
    });

    $("logout-btn").addEventListener("click", async () => {
      try {
        await apiFetch("/api/medical/session/logout", { method: "POST" });
      } finally {
        enterLoginView("");
        showToast("Session fermée.");
      }
    });

    $("patient-register-form").addEventListener("submit", async (evt) => {
      evt.preventDefault();
      try {
        const created = await apiFetch("/api/medical/patients", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            patient_key: $("patient-key-input").value.trim(),
            whatsapp_number: $("patient-whatsapp-input").value.trim(),
          }),
        });
        $("patient-register-form").reset();
        showToast(`Patient ${created.patient_key} enregistré (${created.whatsapp_e164}).`);
        await refreshAll();
      } catch (err) {
        showToast(`Erreur : ${err.message}`, "error");
      }
    });

    $("patient-update-form").addEventListener("submit", async (evt) => {
      evt.preventDefault();
      const patientId = $("patient-update-select").value;
      if (!patientId) return;
      try {
        const updated = await apiFetch(`/api/medical/patients/${patientId}/whatsapp`, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            whatsapp_number: $("patient-new-whatsapp").value.trim(),
            reason: $("patient-update-reason").value.trim(),
          }),
        });
        $("patient-new-whatsapp").value = "";
        $("patient-update-reason").value = "";
        showToast(`Numéro mis à jour pour ${updated.patient_key} (${updated.whatsapp_e164}).`);
        await refreshAll();
      } catch (err) {
        showToast(`Erreur : ${err.message}`, "error");
      }
    });

    $("prescription-upload-form").addEventListener("submit", async (evt) => {
      evt.preventDefault();
      const patientId = $("upload-patient-select").value;
      const fileInput = $("upload-pdf-file");
      if (!patientId || !fileInput.files || fileInput.files.length === 0) return;
      const fd = new FormData();
      fd.append("file", fileInput.files[0]);
      fd.append("replace_existing", $("upload-replace-checkbox").checked ? "true" : "false");
      const reason = $("upload-replace-reason").value.trim();
      if (reason) fd.append("replace_reason", reason);
      try {
        const uploaded = await apiFetch(`/api/medical/patients/${patientId}/prescriptions`, {
          method: "POST",
          body: fd,
        });
        $("prescription-upload-form").reset();
        showToast(`Ordonnance v${uploaded.version} déposée (statut : ${uploaded.authorization_status}).`);
        await refreshAll();
      } catch (err) {
        showToast(`Rejet PDF : ${err.message}`, "error");
      }
    });

    $("doctor-contact-form").addEventListener("submit", async (evt) => {
      evt.preventDefault();
      try {
        const updated = await apiFetch("/api/medical/config/contact-number", {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            contact_number: $("doctor-contact-input").value.trim() || null,
          }),
        });
        state.config = updated;
        renderConfig();
        showToast("Contact médecin mis à jour.");
        await refreshAll();
      } catch (err) {
        showToast(`Erreur : ${err.message}`, "error");
      }
    });

    $("business-id-form").addEventListener("submit", async (evt) => {
      evt.preventDefault();
      try {
        const updated = await apiFetch("/api/medical/config/business-number", {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            business_id: $("business-id-input").value.trim(),
            reason: $("business-id-reason").value.trim() || null,
          }),
        });
        $("business-id-form").reset();
        showToast(`Meta Phone Number ID mis à jour (${updated.business_id}).`);
        await refreshAll();
      } catch (err) {
        showToast(`Erreur : ${err.message}`, "error");
      }
    });

    $("auth-status-filter").addEventListener("change", renderAuthorizations);
    $("delivery-status-filter").addEventListener("change", renderDeliveries);
    $("audit-action-filter").addEventListener("change", renderAudit);
  }

  async function bootstrap() {
    bindEvents();
    try {
      const sessionData = await apiFetch("/api/medical/session/me");
      enterAppView(sessionData);
      switchSection("patients");
      await refreshAll();
    } catch {
      enterLoginView("");
    }
  }

  document.addEventListener("DOMContentLoaded", bootstrap);
})();
