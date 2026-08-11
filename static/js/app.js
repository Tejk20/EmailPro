/* ==========================================================================
   EmailPro - frontend behaviour
   Sidebar, toasts, confirm dialogs, loading overlay and page-specific logic.
   All server communication uses fetch() against Flask JSON endpoints.
   ========================================================================== */

(function () {
  "use strict";

  /* --------------------------- tiny helpers ---------------------------- */
  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.from((root || document).querySelectorAll(sel)); }

  const csrfToken = (document.querySelector('meta[name="csrf-token"]') || {}).content || "";

  async function apiFetch(url, options) {
    const opts = options || {};
    opts.headers = Object.assign({}, opts.headers || {});
    if (csrfToken) opts.headers["X-CSRFToken"] = csrfToken;
    const response = await fetch(url, opts);
    let data = {};
    try { data = await response.json(); } catch (e) { /* non-JSON fallback */ }
    if (!response.ok && !data.message) data.message = "Request failed (" + response.status + ").";
    data._status = response.status;
    return data;
  }

  /* ------------------------------ toasts ------------------------------- */
  function toast(message, type) {
    const container = $("#toastContainer");
    if (!container) return;
    const el = document.createElement("div");
    el.className = "toast toast-" + (type || "success");
    el.textContent = message;
    container.appendChild(el);
    setTimeout(function () {
      el.style.animation = "fadeOut 0.3s ease forwards";
      setTimeout(function () { el.remove(); }, 320);
    }, 3800);
  }

  window.EmailProToast = toast;

  /* ----------------------------- loader --------------------------------- */
  function showLoader(text) {
    const overlay = $("#loadingOverlay");
    if (!overlay) return;
    $("#loadingText").textContent = text || "Working...";
    overlay.classList.add("visible");
  }
  function hideLoader() {
    const overlay = $("#loadingOverlay");
    if (overlay) overlay.classList.remove("visible");
  }
  window.EmailProLoader = { show: showLoader, hide: hideLoader };

  /* ---------------------------- confirm modal --------------------------- */
  const confirmModal = $("#confirmModal");
  let confirmResolve = null;

  function confirmDialog(title, text) {
    $("#confirmTitle").textContent = title || "Are you sure?";
    $("#confirmText").textContent = text || "This action cannot be undone.";
    confirmModal.classList.add("visible");
    return new Promise(function (resolve) { confirmResolve = resolve; });
  }
  function closeConfirm(result) {
    confirmModal.classList.remove("visible");
    if (confirmResolve) { confirmResolve(result); confirmResolve = null; }
  }
  if (confirmModal) {
    $$("[data-confirm]", confirmModal).forEach(function (btn) {
      btn.addEventListener("click", function () {
        closeConfirm(btn.getAttribute("data-confirm") === "ok");
      });
    });
    confirmModal.addEventListener("click", function (e) {
      if (e.target === confirmModal) closeConfirm(false);
    });
  }
  window.EmailProConfirm = confirmDialog;

  /* ----------------------------- sidebar -------------------------------- */
  const sidebar = $("#sidebar");
  const overlayEl = $("#sidebarOverlay");
  const menuToggle = $("#menuToggle");

  if (menuToggle && sidebar) {
    menuToggle.addEventListener("click", function () { openSidebar(true); });
  }
  function openSidebar(open) {
    sidebar.classList.toggle("open", open);
    if (overlayEl) overlayEl.classList.toggle("visible", open);
  }
  if (overlayEl) {
    overlayEl.addEventListener("click", function () { openSidebar(false); });
  }

  /* -------------------------- template rendering ------------------------- */
  function renderTemplate(template, data) {
    /* Replace {{ownerName}} style tokens. Unknown tokens become "". */
    return template.replace(/\{\{\s*(\w+)\s*\}\}/g, function (match, key) {
      return data && Object.prototype.hasOwnProperty.call(data, key) ? String(data[key]) : "";
    });
  }
  window.EmailProRender = renderTemplate;

  /* ========================================================================
     PAGE: Upload
     ======================================================================== */
  function initUpload() {
    const dropzone = $("#dropzone");
    const fileInput = $("#csvFile");
    const browseBtn = $("#browseBtn");
    const uploadBtn = $("#uploadBtn");
    const selectedFile = $("#selectedFile");

    if (!fileInput) return;

    let currentFile = null;

    function setFile(file) {
      currentFile = file;
      if (file) {
        selectedFile.textContent = file.name + " (" + formatBytes(file.size) + ")";
        uploadBtn.disabled = false;
      } else {
        selectedFile.textContent = "";
        uploadBtn.disabled = true;
      }
    }

    browseBtn.addEventListener("click", function () { fileInput.click(); });
    fileInput.addEventListener("change", function () { setFile(fileInput.files[0]); });

    ["dragenter", "dragover"].forEach(function (evt) {
      dropzone.addEventListener(evt, function (e) {
        e.preventDefault();
        dropzone.classList.add("dragover");
      });
    });
    ["dragleave", "drop"].forEach(function (evt) {
      dropzone.addEventListener(evt, function (e) {
        e.preventDefault();
        dropzone.classList.remove("dragover");
      });
    });
    dropzone.addEventListener("drop", function (e) {
      if (e.dataTransfer.files.length) setFile(e.dataTransfer.files[0]);
    });

    /* Upload */
    uploadBtn.addEventListener("click", function () {
      if (!currentFile) return;
      if (!currentFile.name.toLowerCase().endsWith(".csv")) {
        toast("Please choose a .csv file.", "error");
        return;
      }
      showLoader("Uploading CSV...");
      const formData = new FormData();
      formData.append("file", currentFile);

      apiFetch("/upload", { method: "POST", body: formData }).then(function (res) {
        hideLoader();
        toast(res.message, res.success ? "success" : "error");
        if (res.success) {
          $("#previewInfo").textContent = res.imported + " record(s) imported.";
          renderPreview(res.preview);
          setTimeout(function () { location.reload(); }, 1400);
        }
      }).catch(function (err) {
        hideLoader();
        toast("Upload failed: " + err.message, "error");
      });
    });

    function renderPreview(rows) {
      const body = $("#previewBody");
      body.innerHTML = "";
      if (!rows || !rows.length) {
        body.innerHTML = '<tr><td class="text-muted">No records to preview.</td></tr>';
        return;
      }
      rows.forEach(function (row) {
        const tr = document.createElement("tr");
        const td = document.createElement("td");
        td.className = "mono";
        td.textContent = row.email;
        tr.appendChild(td);
        body.appendChild(tr);
      });
    }

    /* Remove duplicates */
    $("#removeDupBtn").addEventListener("click", function () {
      const btn = this;
      EmailProConfirm("Remove duplicate emails?", "Duplicate addresses will be removed from your lead list. This cannot be undone.").then(function (ok) {
        if (!ok) return;
        btn.disabled = true;
        showLoader("Removing duplicates...");
        apiFetch("/remove-duplicates", { method: "POST" }).then(function (res) {
          hideLoader();
          btn.disabled = false;
          toast(res.message, res.success ? "success" : "error");
          setTimeout(function () { location.reload(); }, 1200);
        });
      });
    });

    /* Validate emails */
    $("#validateBtn").addEventListener("click", function () {
      const btn = this;
      btn.disabled = true;
      showLoader("Validating emails...");
      apiFetch("/validate-emails", { method: "POST" }).then(function (res) {
        hideLoader();
        btn.disabled = false;
        toast(res.message, res.success ? "success" : "error");
        setTimeout(function () { location.reload(); }, 1200);
      });
    });
  }

  function formatBytes(bytes) {
    if (bytes < 1024) return bytes + " B";
    if (bytes < 1048576) return (bytes / 1024).toFixed(1) + " KB";
    return (bytes / 1048576).toFixed(1) + " MB";
  }

  /* ========================================================================
     PAGE: Classify
     ======================================================================== */
  function initClassify() {
    const classifyBtn = $("#classifyBtn");
    if (!classifyBtn) return;

    classifyBtn.addEventListener("click", function () {
      const btn = this;
      btn.disabled = true;
      showLoader("Contacting Gemini AI and classifying emails...");

      apiFetch("/classify", { method: "POST" }).then(function (res) {
        hideLoader();
        btn.disabled = false;
        toast(res.message, res.success ? "success" : "error");
        if (res.success && res.results && res.results.length) {
          renderResults(res);
          setTimeout(function () { location.reload(); }, 2600);
        }
      }).catch(function (err) {
        hideLoader();
        btn.disabled = false;
        toast("Classification failed: " + err.message, "error");
      });
    });

    function renderResults(res) {
      $("#resultsCard").classList.remove("hidden");
      $("#resultsSummary").textContent =
        res.total + " emails classified (" + res.business + " business, " + res.individual + " individual).";

      $("#resultPills").innerHTML =
        '<div class="result-pill pill-total">' + res.total + " total</div>" +
        '<div class="result-pill pill-business">' + res.business + " business</div>" +
        '<div class="result-pill pill-individual">' + res.individual + " individual</div>";

      const body = $("#resultsBody");
      body.innerHTML = "";
      res.results.forEach(function (item) {
        const tr = document.createElement("tr");
        const tdEmail = document.createElement("td");
        tdEmail.className = "mono";
        tdEmail.textContent = item.email;
        const tdLabel = document.createElement("td");
        const badge = document.createElement("span");
        badge.className = item.label === "business" ? "badge badge-blue" : "badge badge-teal";
        badge.textContent = item.label;
        tdLabel.appendChild(badge);
        tr.appendChild(tdEmail);
        tr.appendChild(tdLabel);
        body.appendChild(tr);
      });
      $("#resultsCard").scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  /* ========================================================================
     PAGE: Send
     ======================================================================== */
  function initSend() {
    const sendForm = $("#sendForm");
    const testForm = $("#testForm");
    if (!sendForm) return;

    const previewData = window.PREVIEW_DATA || { business: null, individual: null, all: null };
    const subjectInput = $("#subject");
    const templateArea = $("#template");
    const previewSubject = $("#previewSubject");
    const previewAttachment = $("#previewAttachment");
    const previewFrame = $("#previewFrame");
    const previewPlaceholder = $("#previewPlaceholder");

    /* Live-update the subject chip */
    subjectInput.addEventListener("input", function () {
      previewSubject.textContent = subjectInput.value || "—";
    });

    /* Recipient group switching updates which sample data is used */
    let currentGroup = "business";
    $$('input[name="recipients"]').forEach(function (radio) {
      radio.addEventListener("change", function () {
        currentGroup = radio.value;
        renderPreview();
      });
    });

    function sampleData() {
      const rec = previewData[currentGroup];
      return rec ? rec.metadata || {} : {};
    }

    function renderPreview() {
      previewSubject.textContent = subjectInput.value || "—";
      const html = EmailProRender(templateArea.value, sampleData());
      previewFrame.srcdoc = html;
      if (previewPlaceholder) previewPlaceholder.style.display = "none";
    }

    /* Preview button */
    $("#previewBtn").addEventListener("click", function () {
      if (!templateArea.value.trim()) {
        toast("Write an email template first.", "error");
        return;
      }
      renderPreview();
      toast("Preview updated.", "success");
    });

    /* Attachment chip reflects file choice */
    const catalogInput = $("#catalog");
    if (catalogInput) {
      catalogInput.addEventListener("change", function () {
        if (catalogInput.files.length) {
          previewAttachment.textContent = "Attachment: " + catalogInput.files[0].name;
        } else {
          previewAttachment.textContent = "No attachment";
        }
      });
    }

    /* Send campaign */
    sendForm.addEventListener("submit", function (e) {
      e.preventDefault();
      const subject = subjectInput.value.trim();
      const template = templateArea.value.trim();
      if (!subject) return toast("Please enter a subject.", "error");
      if (!template) return toast("Please enter an email template.", "error");

      EmailProConfirm("Send this campaign?", "This will contact all recipients in the selected group. Skipped recipients (already contacted) are not sent to again.").then(function (ok) {
        if (!ok) return;
        const btn = $("#sendBtn");
        btn.disabled = true;
        $("#sendSpinner").classList.remove("hidden");
        showLoader("Sending campaign... this may take a moment.");

        apiFetch("/send", { method: "POST", body: new FormData(sendForm) }).then(function (res) {
          hideLoader();
          btn.disabled = false;
          $("#sendSpinner").classList.add("hidden");
          const type = res.success ? "success" : "error";
          let msg = res.message;
          if (res.test_mode) msg += " [Test mode - no real email was sent]";
          toast(msg, type);
          if (res.success) setTimeout(function () { location.reload(); }, 1800);
        }).catch(function (err) {
          hideLoader();
          btn.disabled = false;
          $("#sendSpinner").classList.add("hidden");
          toast("Send failed: " + err.message, "error");
        });
      });
    });

    /* Test send */
    testForm.addEventListener("submit", function (e) {
      e.preventDefault();
      const recipient = $("#test_recipient").value.trim();
      if (!recipient) return toast("Enter a test recipient address.", "error");

      const btn = $("#testSendBtn");
      btn.disabled = true;
      showLoader("Sending test email...");

      apiFetch("/send-test", { method: "POST", body: new FormData(testForm) }).then(function (res) {
        hideLoader();
        btn.disabled = false;
        let msg = res.message || "";
        if (res.test_mode) msg += " [Test mode - no real email was sent]";
        toast(msg, res.success ? "success" : "error");
        if (res.success) setTimeout(function () { location.reload(); }, 1400);
      }).catch(function (err) {
        hideLoader();
        btn.disabled = false;
        toast("Test send failed: " + err.message, "error");
      });
    });
  }

  /* ========================================================================
     PAGE: Reports (export dropdown)
     ======================================================================== */
  function initReports() {
    const menuBtn = $("#exportMenuBtn");
    const menu = $("#exportMenu");
    if (!menuBtn || !menu) return;
    menuBtn.addEventListener("click", function (e) {
      e.stopPropagation();
      menu.classList.toggle("hidden");
    });
    document.addEventListener("click", function () { menu.classList.add("hidden"); });
  }

  /* ========================================================================
     PAGE: Settings
     ======================================================================== */
  function initSettings() {
    const form = $("#settingsForm");
    if (!form) return;
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      const btn = $('button[type="submit"]', form);
      btn.disabled = true;
      showLoader("Saving settings...");
      apiFetch("/settings", { method: "POST", body: new FormData(form) }).then(function (res) {
        hideLoader();
        btn.disabled = false;
        toast(res.message, res.success ? "success" : "error");
      }).catch(function (err) {
        hideLoader();
        btn.disabled = false;
        toast("Failed to save: " + err.message, "error");
      });
    });
  }

  /* ------------------------------ boot ---------------------------------- */
  document.addEventListener("DOMContentLoaded", function () {
    const page = document.body.getAttribute("data-page");
    if (page === "upload") initUpload();
    else if (page === "classify") initClassify();
    else if (page === "send") initSend();
    else if (page === "reports") initReports();
    else if (page === "settings") initSettings();
  });
})();
