/* ============================================================
   Zalo OA Gateway — Frontend Application Logic (Vanilla JS)
   OA 251005438065116569 — Y tế & Dược phẩm
   ============================================================ */

(function () {
  "use strict";

  const TOKEN_KEY = "zalo_oa_gateway_token";

  const PAGE_META = {
    overview: {
      title: "Tổng quan & Ngân sách VNĐ",
      subtitle: "Theo dõi hiệu suất gửi ZNS, hạn mức ngân sách và hỗ trợ bệnh nhân",
    },
    "oa-direct": {
      title: "Gửi trực tiếp Zalo OA API v3.0 (0đ)",
      subtitle: "Gửi tin Tư vấn 0đ (48h) / Tin Giao dịch OA không qua ZNS và quản lý danh bạ liên kết bệnh nhân",
    },
    zns: {
      title: "Gửi ZNS & Import Excel/CSV",
      subtitle: "Gửi thông báo ZNS đơn lẻ hoặc tải lên danh sách bệnh nhân hàng loạt",
    },
    handover: {
      title: "Hộp thư Handover & Cảnh báo 1–3 sao",
      subtitle: "Phản hồi trực tiếp yêu cầu CSKH và xử lý khẩn cấp đánh giá chưa hài lòng",
    },
    chatbot: {
      title: "Kho FAQ & Kiểm thử Chatbot AI Local (0đ)",
      subtitle: "Quản lý tri thức nội viện 0đ và giả lập luồng trả lời tự động Zalo OA",
    },
    oa: {
      title: "Tag Bệnh nhân & Trạng thái OA Token",
      subtitle: "Phân nhóm bệnh nhân CSKH, kiểm tra cấu hình Production và Access Token",
    },
  };

  const state = {
    token: localStorage.getItem(TOKEN_KEY) || "",
    user: null,
    zaloMode: "sandbox",
    currentSection: "overview",
    oaLinks: [],
    oaLogs: [],
    oaLinksTimer: null,
    oaLogsTimer: null,
    znsLogs: [],
    handoverTickets: [],
    selectedTicketId: null,
    handoverTypeFilter: "all",
    handoverStatusFilter: "open",
    faqs: [],
    tags: [],
    qrConfig: null,
    importFile: null,
    dpTargetInput: null,
    dpViewYear: 2026,
    dpViewMonth: 0, // 0-indexed
  };

  /* ==================== FORMATTERS & UTILITIES ==================== */
  function escapeHtml(value) {
    if (value === null || value === undefined) return "";
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatVnd(amount) {
    const num = Math.round(Number(amount) || 0);
    return num.toLocaleString("vi-VN") + " đ";
  }

  function getVnDateParts(dateObj) {
    const d = dateObj instanceof Date ? dateObj : new Date(dateObj);
    if (Number.isNaN(d.getTime())) return null;
    const fmt = new Intl.DateTimeFormat("en-GB", {
      timeZone: "Asia/Ho_Chi_Minh",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hourCycle: "h23",
    });
    const parts = {};
    for (const p of fmt.formatToParts(d)) {
      if (p.type !== "literal") parts[p.type] = p.value;
    }
    if (parts.hour === "24") parts.hour = "00";
    return parts;
  }

  function formatVnDateTime(value) {
    if (!value) return "—";
    if (typeof value === "string" && /^\d{2}\/\d{2}\/\d{4}(,\s*\d{2}:\d{2}(:\d{2})?)?$/.test(value.trim())) {
      return value.trim();
    }
    const parts = getVnDateParts(value);
    if (!parts) return String(value);
    return `${parts.day}/${parts.month}/${parts.year}, ${parts.hour}:${parts.minute}:${parts.second}`;
  }

  function formatVnDate(dateObj) {
    const parts = getVnDateParts(dateObj || new Date());
    if (!parts) return "";
    return `${parts.day}/${parts.month}/${parts.year}`;
  }

  function parseVnDate(str) {
    if (!str) return null;
    const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(str.trim());
    if (!m) return null;
    const day = parseInt(m[1], 10);
    const month = parseInt(m[2], 10) - 1;
    const year = parseInt(m[3], 10);
    const dt = new Date(year, month, day);
    if (dt.getFullYear() !== year || dt.getMonth() !== month || dt.getDate() !== day) return null;
    return dt;
  }

  function generateIdempotencyKey() {
    const rand = Math.random().toString(36).slice(2, 8).toUpperCase();
    return `ZNS-${Date.now()}-${rand}`;
  }

  function setButtonLoading(btn, isLoading, loadingText) {
    if (!btn) return;
    if (isLoading) {
      btn.dataset.origHtml = btn.innerHTML;
      btn.disabled = true;
      btn.classList.add("is-loading");
      if (loadingText) btn.textContent = loadingText;
    } else {
      btn.disabled = false;
      btn.classList.remove("is-loading");
      if (btn.dataset.origHtml) {
        btn.innerHTML = btn.dataset.origHtml;
        delete btn.dataset.origHtml;
      }
    }
  }

  function showToast(message, type = "success") {
    const container = document.getElementById("toast-container");
    if (!container) return;
    const icons = { success: "✅", error: "❌", warn: "⚠️", info: "ℹ️" };
    const toast = document.createElement("div");
    toast.className = `toast toast-${type}`;
    toast.innerHTML = `
      <span aria-hidden="true">${icons[type] || "ℹ️"}</span>
      <div>${escapeHtml(message)}</div>
      <button type="button" class="toast-close" aria-label="Đóng thông báo">✕</button>
    `;
    const closeBtn = toast.querySelector(".toast-close");
    closeBtn.addEventListener("click", () => toast.remove());
    container.appendChild(toast);
    setTimeout(() => {
      if (toast.parentNode) toast.remove();
    }, 4500);
  }

  function showErrorBanner(elId, message, retryFn) {
    const el = document.getElementById(elId);
    if (!el) return;
    el.classList.remove("hidden");
    el.innerHTML = `
      <span>⚠️ ${escapeHtml(message)}</span>
      ${retryFn ? '<button type="button" class="btn btn-outline btn-xs retry-btn">Thử lại</button>' : ""}
    `;
    if (retryFn) {
      const btn = el.querySelector(".retry-btn");
      if (btn) btn.addEventListener("click", retryFn);
    }
  }

  function hideErrorBanner(elId) {
    const el = document.getElementById(elId);
    if (el) {
      el.classList.add("hidden");
      el.innerHTML = "";
    }
  }

  /* ==================== API CLIENT ==================== */
  async function apiRequest(path, options = {}) {
    const headers = Object.assign({}, options.headers || {});
    if (state.token) {
      headers["Authorization"] = `Bearer ${state.token}`;
    }
    const isFormData = options.body instanceof FormData;
    if (!isFormData && options.body && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }

    let response;
    try {
      response = await fetch(path, {
        method: options.method || "GET",
        headers,
        body: !isFormData && options.body && typeof options.body !== "string"
          ? JSON.stringify(options.body)
          : options.body,
        credentials: "same-origin",
      });
    } catch (_) {
      throw new Error("Không thể kết nối tới máy chủ Zalo OA Gateway. Vui lòng kiểm tra dịch vụ đang chạy.");
    }

    if (response.status === 401 && !options.skipAuthRedirect) {
      handleForceLogout("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.");
      throw new Error("Phiên đăng nhập đã hết hạn.");
    }

    let data = null;
    const ct = response.headers.get("content-type") || "";
    if (ct.includes("application/json")) {
      try {
        data = await response.json();
      } catch (_) {
        data = null;
      }
    } else {
      const text = await response.text();
      data = text ? { detail: text } : null;
    }

    if (!response.ok) {
      let errMsg = `Yêu cầu thất bại (mã ${response.status}).`;
      if (data) {
        if (typeof data.detail === "string") {
          errMsg = data.detail;
        } else if (Array.isArray(data.detail) && data.detail.length > 0) {
          errMsg = data.detail.map((d) => d.msg || JSON.stringify(d)).join("; ");
        } else if (data.message) {
          errMsg = data.message;
        }
      }
      throw new Error(errMsg);
    }

    return data;
  }

  /* ==================== MODE & ROLE UI ==================== */
  function updateModeUI(mode) {
    const normalized = String(mode || "sandbox").toLowerCase();
    state.zaloMode = normalized;
    const isSandbox = normalized === "sandbox";

    const banner = document.getElementById("sandbox-banner");
    const pill = document.getElementById("sidebar-mode-pill");
    const pillText = document.getElementById("sidebar-mode-text");

    if (banner) banner.classList.toggle("hidden", !isSandbox);
    if (pill && pillText) {
      pill.classList.toggle("mode-sandbox", isSandbox);
      pill.classList.toggle("mode-production", !isSandbox);
      pillText.textContent = isSandbox ? "SANDBOX MODE" : "PRODUCTION";
    }
  }

  function isAdmin() {
    return state.user && String(state.user.role).toLowerCase() === "admin";
  }

  function applyRoleGating() {
    const admin = isAdmin();
    document.querySelectorAll(".admin-only").forEach((el) => {
      el.classList.toggle("hidden", !admin);
      if ("disabled" in el) el.disabled = !admin;
    });

    if (state.user) {
      const nameEl = document.getElementById("user-display-name");
      const avatarEl = document.getElementById("user-avatar");
      const badgeEl = document.getElementById("user-role-badge");
      const displayName = state.user.full_name || state.user.username || "Người dùng";
      if (nameEl) nameEl.textContent = displayName;
      if (avatarEl) avatarEl.textContent = displayName.trim().charAt(0).toUpperCase();
      if (badgeEl) {
        badgeEl.textContent = admin ? "Admin" : "CSKH";
        badgeEl.className = admin ? "badge badge-teal" : "badge badge-sky";
      }
    }
  }

  /* ==================== AUTHENTICATION ==================== */
  function showLoginView() {
    document.getElementById("login-view").classList.remove("hidden");
    document.getElementById("app-shell").classList.add("hidden");
  }

  function showAppView() {
    document.getElementById("login-view").classList.add("hidden");
    document.getElementById("app-shell").classList.remove("hidden");
  }

  function handleForceLogout(reason) {
    state.token = "";
    state.user = null;
    localStorage.removeItem(TOKEN_KEY);
    showLoginView();
    if (reason) showToast(reason, "warn");
  }

  async function initAuth() {
    if (!state.token) {
      showLoginView();
      return;
    }
    try {
      const me = await apiRequest("/api/auth/me", { skipAuthRedirect: true });
      state.user = me.user || me;
      if (me.zalo_mode) updateModeUI(me.zalo_mode);
      applyRoleGating();
      showAppView();
      navigateTo("overview");
    } catch (_) {
      state.token = "";
      localStorage.removeItem(TOKEN_KEY);
      showLoginView();
    }
  }

  function bindAuthEvents() {
    const form = document.getElementById("login-form");
    const errEl = document.getElementById("login-error");
    const submitBtn = document.getElementById("login-submit-btn");

    document.getElementById("btn-fill-admin").addEventListener("click", () => {
      document.getElementById("login-username").value = "admin";
      document.getElementById("login-password").value = "Admin@2026";
      errEl.classList.add("hidden");
    });

    document.getElementById("btn-fill-cskh").addEventListener("click", () => {
      document.getElementById("login-username").value = "cskh";
      document.getElementById("login-password").value = "Cskh@2026";
      errEl.classList.add("hidden");
    });

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      errEl.classList.add("hidden");
      const username = document.getElementById("login-username").value.trim();
      const password = document.getElementById("login-password").value;
      if (!username || !password) {
        errEl.textContent = "Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu.";
        errEl.classList.remove("hidden");
        return;
      }

      setButtonLoading(submitBtn, true, "Đang đăng nhập...");
      try {
        const res = await apiRequest("/api/auth/login", {
          method: "POST",
          body: { username, password },
          skipAuthRedirect: true,
        });
        state.token = res.token || res.access_token || "";
        if (state.token) localStorage.setItem(TOKEN_KEY, state.token);
        state.user = res.user || { username, full_name: username, role: res.role || "cskh" };
        if (res.zalo_mode) updateModeUI(res.zalo_mode);
        applyRoleGating();
        showAppView();
        showToast(`Xin chào ${state.user.full_name || state.user.username}!`, "success");
        navigateTo("overview");
      } catch (err) {
        errEl.textContent = err.message || "Sai tài khoản hoặc mật khẩu.";
        errEl.classList.remove("hidden");
      } finally {
        setButtonLoading(submitBtn, false);
      }
    });

    document.getElementById("btn-logout").addEventListener("click", async () => {
      try {
        await apiRequest("/api/auth/logout", { method: "POST", skipAuthRedirect: true });
      } catch (_) {
        // Ignore network errors on logout
      }
      handleForceLogout("Đã đăng xuất an toàn.");
    });
  }

  /* ==================== NAVIGATION ==================== */
  function closeMobileSidebar() {
    document.getElementById("sidebar").classList.remove("open");
    document.getElementById("sidebar-backdrop").classList.add("hidden");
  }

  function navigateTo(section) {
    if (!PAGE_META[section]) section = "overview";
    state.currentSection = section;

    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.section === section);
    });
    document.querySelectorAll(".view-section").forEach((sec) => {
      sec.classList.toggle("hidden", sec.id !== `section-${section}`);
    });

    document.getElementById("page-title").textContent = PAGE_META[section].title;
    document.getElementById("page-subtitle").textContent = PAGE_META[section].subtitle;
    closeMobileSidebar();

    refreshCurrentSection();
  }

  function refreshCurrentSection() {
    switch (state.currentSection) {
      case "overview":
        loadOverview();
        break;
      case "oa-direct":
        loadOaDirectLinks();
        loadOaDirectLogs();
        break;
      case "zns":
        loadZnsLogs();
        break;
      case "handover":
        loadHandoverTickets();
        break;
      case "chatbot":
        loadAiLocalHealth();
        loadFaqs();
        break;
      case "oa":
        loadQrConfig();
        loadOaStatus();
        loadTags();
        break;
    }
  }

  function bindNavEvents() {
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.addEventListener("click", () => navigateTo(btn.dataset.section));
    });
    document.querySelectorAll("[data-goto]").forEach((btn) => {
      btn.addEventListener("click", () => navigateTo(btn.dataset.goto));
    });
    document.getElementById("btn-refresh-current").addEventListener("click", () => {
      refreshCurrentSection();
      showToast("Đã làm mới dữ liệu.", "info");
    });

    const openBtn = document.getElementById("btn-open-sidebar");
    const closeBtn = document.getElementById("btn-close-sidebar");
    const backdrop = document.getElementById("sidebar-backdrop");
    openBtn.addEventListener("click", () => {
      document.getElementById("sidebar").classList.add("open");
      backdrop.classList.remove("hidden");
    });
    closeBtn.addEventListener("click", closeMobileSidebar);
    backdrop.addEventListener("click", closeMobileSidebar);
  }

  /* ==================== 1. OVERVIEW & BUDGET ==================== */
  function renderOverviewSkeleton() {
    const grid = document.getElementById("overview-kpi-grid");
    grid.innerHTML = Array(4)
      .fill(0)
      .map(
        () => `
        <div class="kpi-card">
          <div class="skeleton skeleton-line"></div>
          <div class="skeleton skeleton-big"></div>
          <div class="skeleton skeleton-line" style="width:50%;"></div>
        </div>`
      )
      .join("");
  }

  async function loadOverview() {
    hideErrorBanner("overview-error");
    renderOverviewSkeleton();
    try {
      const data = await apiRequest("/api/dashboard/summary");
      if (data.zalo_mode) updateModeUI(data.zalo_mode);

      const budget = data.budget || data;
      const counts = data.counts || {};
      const zns = data.zns || counts;
      const handover = data.handover || counts;

      const totalSent = Number(counts.zns_sent ?? zns.total_sent ?? zns.zns_sent_total ?? data.total_zns_sent ?? 0);
      const totalFailed = Number(counts.zns_failed ?? zns.total_failed ?? zns.zns_failed_total ?? 0);
      const totalAttempts = Number(counts.zns_total ?? zns.total_attempts ?? totalSent + totalFailed);
      const successRate =
        zns.success_rate !== undefined
          ? Number(zns.success_rate)
          : totalAttempts > 0
            ? Math.round((totalSent / totalAttempts) * 1000) / 10
            : 100;

      const lowRatings = Number(counts.low_rating_open ?? handover.open_low_rating_tickets ?? handover.low_rating_alerts ?? data.low_rating_open ?? 0);
      const openTickets = Number(counts.handover_open ?? handover.open_tickets ?? data.open_handover_tickets ?? 0);

      const monthlyBudget = Number(budget.monthly_budget_vnd ?? 1000000);
      const spentMonth = Number(budget.spent_month_vnd ?? 0);
      const remainingMonth = Number(budget.remaining_month_vnd ?? Math.max(0, monthlyBudget - spentMonth));
      const dailyLimit = Number(budget.daily_limit_vnd ?? 0);
      const percentUsed = Math.min(100, Math.max(0, Number(budget.percent_used ?? (monthlyBudget > 0 ? (spentMonth / monthlyBudget) * 100 : 0))));

      // Update Sidebar Handover Badge
      const navBadge = document.getElementById("nav-handover-badge");
      if (navBadge) {
        navBadge.textContent = String(openTickets);
        navBadge.classList.toggle("hidden", openTickets <= 0);
      }

      document.getElementById("overview-kpi-grid").innerHTML = `
        <div class="kpi-card">
          <div class="kpi-top">
            <span class="kpi-label">Tổng ZNS đã gửi</span>
            <span class="kpi-icon" aria-hidden="true">📨</span>
          </div>
          <div class="kpi-value">${escapeHtml(totalSent.toLocaleString("vi-VN"))}</div>
          <div class="kpi-sub">Tỷ lệ thành công: <strong>${escapeHtml(successRate)}%</strong></div>
        </div>
        <div class="kpi-card">
          <div class="kpi-top">
            <span class="kpi-label">Chi phí ZNS tháng này</span>
            <span class="kpi-icon" aria-hidden="true">💰</span>
          </div>
          <div class="kpi-value">${escapeHtml(formatVnd(spentMonth))}</div>
          <div class="kpi-sub">Hạn mức ngày: <strong>${escapeHtml(formatVnd(dailyLimit))}</strong></div>
        </div>
        <div class="kpi-card">
          <div class="kpi-top">
            <span class="kpi-label">Ticket Handover đang mở</span>
            <span class="kpi-icon" aria-hidden="true">💬</span>
          </div>
          <div class="kpi-value">${escapeHtml(openTickets.toLocaleString("vi-VN"))}</div>
          <div class="kpi-sub">Chờ nhân viên CSKH phản hồi</div>
        </div>
        <div class="kpi-card ${lowRatings > 0 ? "kpi-urgent" : ""}">
          <div class="kpi-top">
            <span class="kpi-label">Cảnh báo đánh giá 1–3 sao</span>
            <span class="kpi-icon" aria-hidden="true">🚨</span>
          </div>
          <div class="kpi-value" style="${lowRatings > 0 ? "color: var(--red-600);" : ""}">${escapeHtml(lowRatings.toLocaleString("vi-VN"))}</div>
          <div class="kpi-sub">${lowRatings > 0 ? "Cần liên hệ bệnh nhân ngay!" : "Chưa có cảnh báo khẩn cấp"}</div>
        </div>
      `;

      document.getElementById("budget-spent-text").textContent = formatVnd(spentMonth);
      document.getElementById("budget-total-text").textContent = formatVnd(monthlyBudget);
      document.getElementById("budget-daily-text").textContent = formatVnd(dailyLimit);
      document.getElementById("budget-remain-text").textContent = formatVnd(remainingMonth);

      const fill = document.getElementById("budget-progress-fill");
      const bar = document.getElementById("budget-progress-bar");
      const statusBadge = document.getElementById("budget-status-badge");
      fill.style.width = `${percentUsed}%`;
      bar.setAttribute("aria-valuenow", String(Math.round(percentUsed)));
      fill.classList.remove("warn", "danger");

      if (percentUsed >= 90) {
        fill.classList.add("danger");
        statusBadge.className = "badge badge-red";
        statusBadge.textContent = `Sắp chạm trần (${percentUsed.toFixed(1)}%)`;
      } else if (percentUsed >= 75) {
        fill.classList.add("warn");
        statusBadge.className = "badge badge-amber";
        statusBadge.textContent = `Cần lưu ý (${percentUsed.toFixed(1)}%)`;
      } else {
        statusBadge.className = "badge badge-green";
        statusBadge.textContent = `Trong hạn mức (${percentUsed.toFixed(1)}%)`;
      }
    } catch (err) {
      document.getElementById("overview-kpi-grid").innerHTML = "";
      showErrorBanner("overview-error", err.message, loadOverview);
    }
  }

  /* ==================== 1B. OA DIRECT API v3.0 (0đ) ==================== */
  function generateOaDirectIdemKey() {
    const rand = Math.random().toString(36).slice(2, 8).toUpperCase();
    return `OA-${Date.now()}-${rand}`;
  }

  function isLinkWithin48h(link) {
    if (!link) return false;
    if (typeof link.within_48h_free === "boolean") return link.within_48h_free;
    if (typeof link.within_48h === "boolean") return link.within_48h;
    if (typeof link.is_within_48h === "boolean") return link.is_within_48h;
    if (typeof link.cs_window_open === "boolean") return link.cs_window_open;
    if (typeof link.can_send_cs === "boolean") return link.can_send_cs;
    if (typeof link.window_48h_active === "boolean") return link.window_48h_active;
    const raw = link.last_interaction_at || link.last_message_at || link.updated_at;
    if (!raw) return false;
    const dt = new Date(raw);
    if (Number.isNaN(dt.getTime())) return false;
    return Date.now() - dt.getTime() <= 48 * 3600 * 1000;
  }

  function updateOaDirectSelectedBadge(link) {
    const badge = document.getElementById("oa-direct-selected-badge");
    if (!badge) return;
    if (!link) {
      badge.className = "badge badge-slate hidden";
      badge.textContent = "Chưa chọn";
      return;
    }
    if (isLinkWithin48h(link)) {
      badge.className = "badge badge-green";
      badge.textContent = "Trong 48h • 0đ";
    } else {
      badge.className = "badge badge-sky";
      badge.textContent = "Follower • Giao dịch OA";
    }
  }

  function populateOaDirectPatientDropdown() {
    const sel = document.getElementById("oa-direct-patient-select");
    if (!sel) return;
    const prevVal = sel.value;
    const optionsHtml = [
      '<option value="">-- Chọn bệnh nhân đã liên kết OA (hoặc tự nhập bên dưới) --</option>',
      ...state.oaLinks.map((item) => {
        const name = item.display_name || item.patient_name || "Bệnh nhân";
        const sub = item.phone || item.patient_code || item.zalo_user_id || "";
        const tag = isLinkWithin48h(item) ? "48h 0đ" : "Follower";
        return `<option value="${escapeHtml(item.id)}">${escapeHtml(name)} — ${escapeHtml(sub)} [${escapeHtml(tag)}]</option>`;
      }),
    ];
    sel.innerHTML = optionsHtml.join("");
    if (prevVal && state.oaLinks.some((x) => String(x.id) === String(prevVal))) {
      sel.value = prevVal;
    }
  }

  function selectOaLinkForSending(link) {
    if (!link) return;
    const sel = document.getElementById("oa-direct-patient-select");
    if (sel) sel.value = String(link.id);
    document.getElementById("oa-direct-phone").value = link.phone || "";
    document.getElementById("oa-direct-patient-code").value = link.patient_code || "";
    document.getElementById("oa-direct-user-id").value = link.zalo_user_id || "";
    updateOaDirectSelectedBadge(link);
  }

  function renderOaDirectLinksTable() {
    const tbody = document.getElementById("oa-links-tbody");
    const countBadge = document.getElementById("oa-links-count-badge");
    if (!tbody) return;

    if (countBadge) {
      countBadge.textContent = `${state.oaLinks.length} liên kết`;
    }

    if (state.oaLinks.length === 0) {
      tbody.innerHTML = `
        <tr>
          <td colspan="7">
            <div class="empty-state">
              <div class="empty-icon">🔗</div>
              <h4>Chưa có bệnh nhân nào liên kết Zalo OA</h4>
              <p>Thêm liên kết trực tiếp ở biểu mẫu trên hoặc thử gửi SĐT trong tab Giả lập Chatbot để tự động liên kết.</p>
            </div>
          </td>
        </tr>`;
      return;
    }

    tbody.innerHTML = state.oaLinks
      .map((item) => {
        const in48h = isLinkWithin48h(item);
        const windowBadge = in48h
          ? '<span class="badge badge-green">Trong 48h • 0đ</span>'
          : '<span class="badge badge-sky">Follower • Giao dịch OA</span>';
        const lastTime = formatVnDateTime(
          item.last_interaction_vn || item.last_interaction_at_vn || item.last_interaction_at || item.updated_at_vn || item.updated_at || item.created_at_vn || item.created_at
        );
        return `
          <tr>
            <td><strong>${escapeHtml(item.display_name || item.patient_name || "—")}</strong></td>
            <td class="mono">${escapeHtml(item.phone || "—")}</td>
            <td class="mono">${escapeHtml(item.patient_code || "—")}</td>
            <td class="mono small-muted">${escapeHtml(item.zalo_user_id || "—")}</td>
            <td>${windowBadge}</td>
            <td class="mono small-muted">${escapeHtml(lastTime)}</td>
            <td class="text-right">
              <div class="oa-action-group">
                <button type="button" class="btn btn-outline btn-xs" data-oa-pick-link="${escapeHtml(item.id)}" title="Chọn bệnh nhân này để gửi tin OA">Chọn gửi</button>
                <button type="button" class="btn btn-danger btn-xs" data-oa-delete-link="${escapeHtml(item.id)}">Xóa</button>
              </div>
            </td>
          </tr>`;
      })
      .join("");

    tbody.querySelectorAll("[data-oa-pick-link]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const found = state.oaLinks.find((x) => String(x.id) === String(btn.dataset.oaPickLink));
        if (found) {
          selectOaLinkForSending(found);
          const formEl = document.getElementById("oa-direct-send-form");
          if (formEl) formEl.scrollIntoView({ behavior: "smooth", block: "start" });
          const msgEl = document.getElementById("oa-direct-message");
          if (msgEl) msgEl.focus();
        }
      });
    });

    tbody.querySelectorAll("[data-oa-delete-link]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.oaDeleteLink;
        if (!window.confirm("Bạn có chắc muốn xóa liên kết bệnh nhân này không?")) return;
        setButtonLoading(btn, true);
        try {
          await apiRequest(`/api/oa-direct/links/${encodeURIComponent(id)}`, { method: "DELETE" });
          showToast("Đã xóa liên kết bệnh nhân.", "success");
          await loadOaDirectLinks();
        } catch (err) {
          showToast(err.message, "error");
        } finally {
          setButtonLoading(btn, false);
        }
      });
    });
  }

  async function loadOaDirectLinks(queryOverride) {
    hideErrorBanner("oa-links-error");
    const tbody = document.getElementById("oa-links-tbody");
    const searchEl = document.getElementById("oa-links-search");
    const q = queryOverride !== undefined ? queryOverride : (searchEl ? searchEl.value.trim() : "");
    if (tbody) {
      tbody.innerHTML = `
        <tr><td colspan="7"><div class="skeleton skeleton-line" style="width:100%;height:20px;"></div></td></tr>
        <tr><td colspan="7"><div class="skeleton skeleton-line" style="width:80%;height:20px;"></div></td></tr>`;
    }
    try {
      const qs = `?q=${encodeURIComponent(q)}`;
      const res = await apiRequest(`/api/oa-direct/links${qs}`);
      state.oaLinks = Array.isArray(res) ? res : (res.items || []);
      populateOaDirectPatientDropdown();
      renderOaDirectLinksTable();
    } catch (err) {
      if (tbody) tbody.innerHTML = "";
      showErrorBanner("oa-links-error", err.message, () => loadOaDirectLinks());
    }
  }

  function renderOaDirectChannelBadge(channel) {
    const ch = String(channel || "").toLowerCase();
    if (ch === "oa_cs") return '<span class="badge badge-green">oa_cs • Tư vấn 0đ</span>';
    if (ch === "oa_transaction") return '<span class="badge badge-sky">oa_transaction • Giao dịch</span>';
    if (ch === "oa_promotion") return '<span class="badge badge-teal">oa_promotion • Truyền thông</span>';
    if (ch === "zns_fallback" || ch === "zns") return '<span class="badge badge-amber">zns_fallback • Dự phòng ZNS</span>';
    if (!ch) return '<span class="badge badge-slate">—</span>';
    return `<span class="badge badge-slate">${escapeHtml(ch)}</span>`;
  }

  function renderOaDirectStatusBadge(log) {
    const st = String(log.status || "").toLowerCase();
    const isSandbox = String(log.zalo_mode || "").toLowerCase() === "sandbox";
    if (st === "sent" && isSandbox) return '<span class="badge badge-green">Đã gửi (Sandbox)</span>';
    if (st === "sent") return '<span class="badge badge-green">Đã gửi</span>';
    if (st === "unlinked") return '<span class="badge badge-amber">Chưa liên kết OA</span>';
    if (st === "fallback_zns") return '<span class="badge badge-sky">Dự phòng ZNS</span>';
    if (st === "duplicate" || log.duplicate_skipped) return '<span class="badge badge-slate">Trùng bỏ qua</span>';
    return '<span class="badge badge-red">Thất bại</span>';
  }

  function renderOaDirectLogsTable() {
    const tbody = document.getElementById("oa-logs-tbody");
    if (!tbody) return;

    if (state.oaLogs.length === 0) {
      tbody.innerHTML = `
        <tr>
          <td colspan="6">
            <div class="empty-state">
              <div class="empty-icon">📭</div>
              <h4>Chưa có lịch sử gửi trực tiếp OA phù hợp</h4>
              <p>Hãy thử gửi một tin nhắn trực tiếp OA (0đ) ở thẻ phía trên hoặc thay đổi bộ lọc tìm kiếm.</p>
            </div>
          </td>
        </tr>`;
      return;
    }

    tbody.innerHTML = state.oaLogs
      .map((item) => {
        const recipientName = item.display_name || item.patient_name || item.recipient_name || "—";
        const recipientSub = [item.phone, item.patient_code, item.zalo_user_id].filter(Boolean).join(" • ");
        const actualChannel = item.actual_channel || item.channel_used || item.channel_type || "";
        const costNum = Number(item.cost_vnd ?? 0);
        const costStyle = costNum === 0 ? "color:var(--green-700);" : "color:var(--amber-700);";
        const titleLine = item.title ? `<div><strong>${escapeHtml(item.title)}</strong></div>` : "";
        const msgLine = item.message ? `<div class="oa-msg-preview">${escapeHtml(item.message)}</div>` : "";
        const errLine = item.error_message
          ? `<div style="color:var(--red-700);font-size:12px;margin-top:3px;">⚠️ ${escapeHtml(item.error_message)}</div>`
          : "";
        const idemLine = item.idempotency_key
          ? `<div class="mono small-muted" style="margin-top:2px;">Key: ${escapeHtml(item.idempotency_key)}</div>`
          : "";

        return `
          <tr>
            <td class="mono">${escapeHtml(formatVnDateTime(item.created_at_vn || item.created_at))}</td>
            <td>
              <div><strong>${escapeHtml(recipientName)}</strong></div>
              ${recipientSub ? `<div class="mono small-muted">${escapeHtml(recipientSub)}</div>` : ""}
            </td>
            <td>${renderOaDirectChannelBadge(actualChannel)}</td>
            <td>${renderOaDirectStatusBadge(item)}</td>
            <td class="text-right mono"><strong style="${costStyle}">${escapeHtml(formatVnd(costNum))}</strong></td>
            <td>${titleLine}${msgLine}${errLine}${idemLine}</td>
          </tr>`;
      })
      .join("");
  }

  async function loadOaDirectLogs() {
    hideErrorBanner("oa-logs-error");
    const tbody = document.getElementById("oa-logs-tbody");
    if (tbody) {
      tbody.innerHTML = `
        <tr><td colspan="6"><div class="skeleton skeleton-line" style="width:100%;height:20px;"></div></td></tr>
        <tr><td colspan="6"><div class="skeleton skeleton-line" style="width:85%;height:20px;"></div></td></tr>`;
    }
    try {
      const status = document.getElementById("oa-logs-filter-status").value;
      const channelType = document.getElementById("oa-logs-filter-channel").value;
      const q = document.getElementById("oa-logs-search").value.trim();
      const params = new URLSearchParams({
        status,
        channel_type: channelType,
        q,
        limit: "50",
      });
      const res = await apiRequest(`/api/oa-direct/logs?${params.toString()}`);
      state.oaLogs = Array.isArray(res) ? res : (res.items || []);
      renderOaDirectLogsTable();
    } catch (err) {
      if (tbody) tbody.innerHTML = "";
      showErrorBanner("oa-logs-error", err.message, loadOaDirectLogs);
    }
  }

  function bindOaDirectEvents() {
    const idemInput = document.getElementById("oa-direct-idempotency");
    if (idemInput) idemInput.value = generateOaDirectIdemKey();

    document.getElementById("btn-oa-direct-gen-idem").addEventListener("click", () => {
      document.getElementById("oa-direct-idempotency").value = generateOaDirectIdemKey();
    });

    const patientSelect = document.getElementById("oa-direct-patient-select");
    patientSelect.addEventListener("change", () => {
      const val = patientSelect.value;
      if (!val) {
        updateOaDirectSelectedBadge(null);
        return;
      }
      const found = state.oaLinks.find((x) => String(x.id) === String(val));
      if (found) selectOaLinkForSending(found);
    });

    ["oa-direct-phone", "oa-direct-patient-code", "oa-direct-user-id"].forEach((id) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.addEventListener("input", () => {
        if (patientSelect.value) {
          patientSelect.value = "";
          updateOaDirectSelectedBadge(null);
        }
      });
    });

    document.getElementById("btn-oa-direct-reset").addEventListener("click", () => {
      document.getElementById("oa-direct-title").value = "";
      document.getElementById("oa-direct-message").value = "";
      document.getElementById("oa-direct-idempotency").value = generateOaDirectIdemKey();
      const fb = document.getElementById("oa-direct-send-feedback");
      if (fb) fb.className = "hidden";
    });

    // Submit Send Direct OA
    const sendForm = document.getElementById("oa-direct-send-form");
    const sendBtn = document.getElementById("btn-oa-direct-send");
    const feedbackEl = document.getElementById("oa-direct-send-feedback");

    sendForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      feedbackEl.className = "hidden";

      const zaloUserId = document.getElementById("oa-direct-user-id").value.trim();
      const phone = document.getElementById("oa-direct-phone").value.trim();
      const patientCode = document.getElementById("oa-direct-patient-code").value.trim();
      const deliveryStrategy = document.getElementById("oa-direct-strategy").value;
      const channelType = document.getElementById("oa-direct-channel").value;
      const title = document.getElementById("oa-direct-title").value.trim();
      const message = document.getElementById("oa-direct-message").value.trim();
      const idempotencyKey = document.getElementById("oa-direct-idempotency").value.trim();

      if (!zaloUserId && !phone && !patientCode) {
        feedbackEl.className = "alert-box alert-red";
        feedbackEl.innerHTML = "<span>⚠️</span><div>Vui lòng chọn bệnh nhân đã liên kết OA hoặc nhập ít nhất 1 thông tin: <strong>SĐT</strong>, <strong>Mã BN</strong> hoặc <strong>zalo_user_id</strong>.</div>";
        return;
      }
      if (!message) {
        feedbackEl.className = "alert-box alert-red";
        feedbackEl.innerHTML = "<span>⚠️</span><div>Vui lòng nhập nội dung tin nhắn cần gửi.</div>";
        return;
      }

      const payload = {
        channel_type: channelType,
        delivery_strategy: deliveryStrategy,
        message,
      };
      if (zaloUserId) payload.zalo_user_id = zaloUserId;
      if (phone) payload.phone = phone;
      if (patientCode) payload.patient_code = patientCode;
      if (title) payload.title = title;
      if (idempotencyKey) payload.idempotency_key = idempotencyKey;

      setButtonLoading(sendBtn, true, "Đang gửi qua Zalo OA...");
      try {
        const res = await apiRequest("/api/oa-direct/send", {
          method: "POST",
          body: payload,
        });

        const st = String(res.status || "").toLowerCase();
        const usedChannel = res.actual_channel || res.channel_used || res.channel_type || channelType;
        const costText = formatVnd(res.cost_vnd ?? 0);
        const timeText = formatVnDateTime(res.created_at_vn || res.created_at || new Date());

        if (res.duplicate_skipped || st === "duplicate") {
          feedbackEl.className = "alert-box alert-amber";
          feedbackEl.innerHTML = `<span>🔁</span><div><strong>Đã bỏ qua tin trùng lặp!</strong> Idempotency Key này đã được gửi trước đó (Chi phí: <strong>0 đ</strong>).</div>`;
          showToast("Phát hiện trùng Idempotency Key — đã bỏ qua an toàn.", "warn");
        } else if (st === "unlinked") {
          feedbackEl.className = "alert-box alert-amber";
          feedbackEl.innerHTML = `<span>🔗</span><div><strong>Bệnh nhân chưa liên kết Zalo OA!</strong> ${escapeHtml(res.error_message || res.detail || "Không tìm thấy zalo_user_id tương ứng.")} Hãy hướng dẫn bệnh nhân quét QR <code>https://zalo.me/251005438065116569</code> và nhắn SĐT 1 lần, hoặc chọn chiến lược <strong>Dự phòng ZNS</strong>.</div>`;
          showToast("Bệnh nhân chưa liên kết OA — chưa gửi tin.", "warn");
        } else if (st === "fallback_zns") {
          feedbackEl.className = "alert-box alert-sky";
          feedbackEl.innerHTML = `<span>📨</span><div><strong>Đã chuyển sang Dự phòng ZNS!</strong> Bệnh nhân chưa Follow OA nên hệ thống tự động gửi qua kênh <code>${escapeHtml(usedChannel)}</code> • Chi phí: <strong>${escapeHtml(costText)}</strong> • Lúc ${escapeHtml(timeText)}</div>`;
          showToast(`Đã gửi qua ZNS dự phòng (${costText}).`, "info");
        } else if (st === "sent") {
          feedbackEl.className = "alert-box alert-green";
          feedbackEl.innerHTML = `<span>✅</span><div><strong>Gửi trực tiếp Zalo OA thành công!</strong> Kênh: <code>${escapeHtml(usedChannel)}</code> • Chế độ: <code>${escapeHtml(res.zalo_mode || state.zaloMode)}</code> • Chi phí: <strong>${escapeHtml(costText)}</strong> • Lúc ${escapeHtml(timeText)}</div>`;
          showToast(`Gửi trực tiếp OA thành công (${costText})!`, "success");
        } else {
          feedbackEl.className = "alert-box alert-red";
          feedbackEl.innerHTML = `<span>❌</span><div><strong>Gửi tin OA thất bại:</strong> ${escapeHtml(res.error_message || res.detail || "Lỗi không xác định")}</div>`;
          showToast(res.error_message || "Gửi tin OA thất bại", "error");
        }

        loadOaDirectLogs();
      } catch (err) {
        feedbackEl.className = "alert-box alert-red";
        feedbackEl.innerHTML = `<span>❌</span><div>${escapeHtml(err.message)}</div>`;
        showToast(err.message, "error");
      } finally {
        setButtonLoading(sendBtn, false);
      }
    });

    // Add/Update Patient Link Form
    const linkForm = document.getElementById("oa-link-form");
    const linkSaveBtn = document.getElementById("btn-oa-link-save");
    linkForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const zaloUserId = document.getElementById("oa-link-user-id").value.trim();
      const phone = document.getElementById("oa-link-phone").value.trim();
      const patientCode = document.getElementById("oa-link-patient-code").value.trim();
      const displayName = document.getElementById("oa-link-display-name").value.trim();

      if (!zaloUserId || !phone) {
        showToast("Vui lòng nhập đầy đủ Zalo User ID và Số điện thoại để tạo liên kết.", "warn");
        return;
      }

      setButtonLoading(linkSaveBtn, true, "Đang lưu...");
      try {
        await apiRequest("/api/oa-direct/links", {
          method: "POST",
          body: {
            zalo_user_id: zaloUserId,
            phone,
            patient_code: patientCode,
            display_name: displayName,
            is_follower: true,
          },
        });
        document.getElementById("oa-link-user-id").value = "";
        document.getElementById("oa-link-phone").value = "";
        document.getElementById("oa-link-patient-code").value = "";
        document.getElementById("oa-link-display-name").value = "";
        showToast("Đã lưu liên kết bệnh nhân thành công.", "success");
        await loadOaDirectLinks();
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        setButtonLoading(linkSaveBtn, false);
      }
    });

    // Search Links (debounced)
    document.getElementById("oa-links-search").addEventListener("input", () => {
      clearTimeout(state.oaLinksTimer);
      state.oaLinksTimer = setTimeout(() => loadOaDirectLinks(), 250);
    });

    // Filter & Search Logs
    document.getElementById("oa-logs-filter-status").addEventListener("change", loadOaDirectLogs);
    document.getElementById("oa-logs-filter-channel").addEventListener("change", loadOaDirectLogs);
    document.getElementById("oa-logs-search").addEventListener("input", () => {
      clearTimeout(state.oaLogsTimer);
      state.oaLogsTimer = setTimeout(() => loadOaDirectLogs(), 250);
    });
  }

  /* ==================== 2. ZNS & BULK IMPORT ==================== */
  function updateZnsTemplateFields() {
    const type = document.getElementById("zns-template-type").value;
    document.getElementById("zns-fields-appointment").classList.toggle("hidden", type !== "appointment");
    document.getElementById("zns-fields-result").classList.toggle("hidden", type !== "result");
    document.getElementById("zns-fields-rating").classList.toggle("hidden", type !== "rating");

    const costBadge = document.getElementById("zns-unit-cost-badge");
    costBadge.textContent = type === "rating" ? "220 đ / tin" : "250 đ / tin";
  }

  function renderZnsStatusBadge(log) {
    const st = String(log.status || "").toLowerCase();
    const isSandbox = String(log.zalo_mode || "").toLowerCase() === "sandbox";
    if (st === "sent" && isSandbox) return '<span class="badge badge-amber">Đã gửi (Sandbox)</span>';
    if (st === "sent") return '<span class="badge badge-green">Đã gửi</span>';
    if (st === "duplicate" || log.duplicate_skipped) return '<span class="badge badge-slate">Trùng bỏ qua</span>';
    if (st === "blocked") return '<span class="badge badge-amber">Bị chặn</span>';
    return '<span class="badge badge-red">Thất bại</span>';
  }

  function renderZnsLogsTable() {
    const tbody = document.getElementById("zns-logs-tbody");
    const statusFilter = document.getElementById("zns-filter-status").value;
    const tplFilter = document.getElementById("zns-filter-template").value;
    const search = document.getElementById("zns-search-input").value.trim().toLowerCase();

    const filtered = state.znsLogs.filter((item) => {
      if (statusFilter) {
        if (statusFilter === "sandbox_sent") {
          if (!(item.status === "sent" && item.zalo_mode === "sandbox")) return false;
        } else if (statusFilter === "sent") {
          if (!(item.status === "sent" && item.zalo_mode !== "sandbox")) return false;
        } else if (item.status !== statusFilter) {
          return false;
        }
      }
      if (tplFilter && item.template_type !== tplFilter) return false;
      if (search) {
        const patient = String((item.template_data && item.template_data.patient_name) || "").toLowerCase();
        const phone = String(item.phone || "").toLowerCase();
        const idem = String(item.idempotency_key || "").toLowerCase();
        if (!patient.includes(search) && !phone.includes(search) && !idem.includes(search)) return false;
      }
      return true;
    });

    if (filtered.length === 0) {
      tbody.innerHTML = `
        <tr>
          <td colspan="6">
            <div class="empty-state">
              <div class="empty-icon">📭</div>
              <h4>Chưa có lịch sử gửi ZNS phù hợp</h4>
              <p>Hãy thử gửi một tin ZNS nhanh ở biểu mẫu phía trên hoặc thay đổi bộ lọc tìm kiếm.</p>
            </div>
          </td>
        </tr>`;
      return;
    }

    const tplLabels = {
      appointment: "Lịch hẹn khám",
      result: "Kết quả CLS/XN",
      rating: "Khảo sát hài lòng",
    };

    tbody.innerHTML = filtered
      .map((item) => {
        const patientName = (item.template_data && item.template_data.patient_name) || "—";
        const note = item.error_message
          ? `<span style="color:var(--red-700);">${escapeHtml(item.error_message)}</span>`
          : `<span class="mono small-muted">${escapeHtml(item.idempotency_key || "—")}</span>`;
        return `
          <tr>
            <td class="mono">${escapeHtml(formatVnDateTime(item.created_at_vn || item.created_at))}</td>
            <td>
              <div><strong>${escapeHtml(patientName)}</strong></div>
              <div class="mono small-muted">${escapeHtml(item.phone)}</div>
            </td>
            <td><span class="badge badge-teal">${escapeHtml(tplLabels[item.template_type] || item.template_type)}</span></td>
            <td>${renderZnsStatusBadge(item)}</td>
            <td class="text-right mono"><strong>${escapeHtml(formatVnd(item.cost_vnd))}</strong></td>
            <td>${note}</td>
          </tr>`;
      })
      .join("");
  }

  async function loadZnsLogs() {
    hideErrorBanner("zns-logs-error");
    const tbody = document.getElementById("zns-logs-tbody");
    tbody.innerHTML = `
      <tr><td colspan="6"><div class="skeleton skeleton-line" style="width:100%;height:20px;"></div></td></tr>
      <tr><td colspan="6"><div class="skeleton skeleton-line" style="width:85%;height:20px;"></div></td></tr>`;
    try {
      const res = await apiRequest("/api/zns/logs?limit=100");
      state.znsLogs = Array.isArray(res) ? res : (res.items || []);
      renderZnsLogsTable();
    } catch (err) {
      tbody.innerHTML = "";
      showErrorBanner("zns-logs-error", err.message, loadZnsLogs);
    }
  }

  function bindZnsEvents() {
    const tplSelect = document.getElementById("zns-template-type");
    tplSelect.addEventListener("change", updateZnsTemplateFields);
    updateZnsTemplateFields();

    // Default dates to today (VN)
    const todayStr = formatVnDate(new Date());
    document.getElementById("zns-appt-date").value = todayStr;
    document.getElementById("zns-visit-date").value = todayStr;
    document.getElementById("zns-idempotency").value = generateIdempotencyKey();

    document.getElementById("btn-gen-idempotency").addEventListener("click", () => {
      document.getElementById("zns-idempotency").value = generateIdempotencyKey();
    });

    // Single ZNS Submit
    const sendForm = document.getElementById("zns-send-form");
    const sendBtn = document.getElementById("btn-zns-send");
    const feedbackEl = document.getElementById("zns-send-feedback");

    sendForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      feedbackEl.className = "hidden";
      const templateType = tplSelect.value;
      const phone = document.getElementById("zns-phone").value.trim();
      const patientName = document.getElementById("zns-patient-name").value.trim();
      const patientCode = document.getElementById("zns-patient-code").value.trim();
      const idemKey = document.getElementById("zns-idempotency").value.trim() || null;

      if (!phone || !patientName) {
        feedbackEl.className = "alert-box alert-red";
        feedbackEl.innerHTML = "<span>⚠️</span><div>Vui lòng nhập đầy đủ Số điện thoại và Họ tên bệnh nhân.</div>";
        return;
      }

      const templateData = { patient_name: patientName };
      if (patientCode) templateData.result_code = patientCode;

      if (templateType === "appointment") {
        const apptDate = document.getElementById("zns-appt-date").value.trim();
        const apptTime = document.getElementById("zns-appt-time").value.trim() || "08:30";
        if (!parseVnDate(apptDate)) {
          feedbackEl.className = "alert-box alert-red";
          feedbackEl.innerHTML = "<span>⚠️</span><div>Ngày hẹn khám không đúng định dạng dd/mm/yyyy.</div>";
          return;
        }
        templateData.appointment_time = `${apptDate} ${apptTime}`;
        templateData.department = document.getElementById("zns-department").value.trim() || "Khoa Khám bệnh";
        templateData.doctor_name = document.getElementById("zns-doctor").value.trim();
      } else if (templateType === "result") {
        templateData.result_type = document.getElementById("zns-result-type").value.trim();
        templateData.visit_date = todayStr;
        templateData.portal_url = document.getElementById("zns-result-url").value.trim();
      } else if (templateType === "rating") {
        templateData.visit_date = document.getElementById("zns-visit-date").value.trim() || todayStr;
        templateData.department = document.getElementById("zns-service-name").value.trim();
      }

      setButtonLoading(sendBtn, true, "Đang gửi ZNS...");
      try {
        const res = await apiRequest("/api/zns/send", {
          method: "POST",
          body: {
            phone,
            template_type: templateType,
            template_data: templateData,
            idempotency_key: idemKey,
          },
        });
        if (res.duplicate_skipped) {
          feedbackEl.className = "alert-box alert-amber";
          feedbackEl.innerHTML = `<span>🔁</span><div><strong>Đã bỏ qua tin trùng lặp!</strong> Idempotency Key này đã được gửi trước đó (Cước phát sinh: 0 đ).</div>`;
          showToast("Phát hiện gửi trùng Idempotency Key — đã bỏ qua an toàn.", "warn");
        } else if (res.status === "sent") {
          feedbackEl.className = "alert-box alert-green";
          feedbackEl.innerHTML = `<span>✅</span><div><strong>Gửi ZNS thành công!</strong> Chế độ: <code>${escapeHtml(res.zalo_mode)}</code> • Cước: <strong>${escapeHtml(formatVnd(res.cost_vnd))}</strong> • Lúc ${escapeHtml(res.created_at_vn)}</div>`;
          showToast(`Gửi ZNS thành công (${formatVnd(res.cost_vnd)})`, "success");
        } else {
          feedbackEl.className = "alert-box alert-red";
          feedbackEl.innerHTML = `<span>❌</span><div><strong>Gửi ZNS thất bại:</strong> ${escapeHtml(res.error_message || "Lỗi không xác định")}</div>`;
          showToast(res.error_message || "Gửi ZNS thất bại", "error");
        }
        loadZnsLogs();
      } catch (err) {
        feedbackEl.className = "alert-box alert-red";
        feedbackEl.innerHTML = `<span>❌</span><div>${escapeHtml(err.message)}</div>`;
        showToast(err.message, "error");
      } finally {
        setButtonLoading(sendBtn, false);
      }
    });

    // Download Excel Template (with Bearer token)
    document.getElementById("btn-download-template").addEventListener("click", async () => {
      const btn = document.getElementById("btn-download-template");
      const tpl = document.getElementById("import-template-type").value;
      setButtonLoading(btn, true, "Đang tải...");
      try {
        const resp = await fetch(`/api/zns/template-xlsx?template_type=${encodeURIComponent(tpl)}`, {
          headers: state.token ? { Authorization: `Bearer ${state.token}` } : {},
        });
        if (!resp.ok) throw new Error("Không thể tải tệp Excel mẫu.");
        const blob = await resp.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `zns_mau_${tpl}.xlsx`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
        showToast("Đã tải xuống tệp Excel mẫu.", "success");
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        setButtonLoading(btn, false);
      }
    });

    // Drag & Drop / File Picker
    const dropzone = document.getElementById("import-dropzone");
    const fileInput = document.getElementById("import-file-input");
    const fileNameEl = document.getElementById("import-file-name");
    const importBtn = document.getElementById("btn-zns-import");

    function selectImportFile(file) {
      if (!file) return;
      state.importFile = file;
      fileNameEl.innerHTML = `Đã chọn: <strong>${escapeHtml(file.name)}</strong> (${Math.max(1, Math.round(file.size / 1024))} KB)`;
      importBtn.disabled = false;
    }

    dropzone.addEventListener("click", () => fileInput.click());
    dropzone.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        fileInput.click();
      }
    });
    fileInput.addEventListener("change", () => {
      if (fileInput.files && fileInput.files[0]) selectImportFile(fileInput.files[0]);
    });
    dropzone.addEventListener("dragover", (e) => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    });
    dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
    dropzone.addEventListener("drop", (e) => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
      if (e.dataTransfer.files && e.dataTransfer.files[0]) selectImportFile(e.dataTransfer.files[0]);
    });

    // Bulk Import Submit
    importBtn.addEventListener("click", async () => {
      if (!state.importFile) return;
      const resultBox = document.getElementById("import-result-box");
      resultBox.classList.add("hidden");
      setButtonLoading(importBtn, true, "Đang xử lý Import...");
      try {
        const fd = new FormData();
        fd.append("file", state.importFile);
        fd.append("template_type", document.getElementById("import-template-type").value);

        const res = await apiRequest("/api/zns/import", {
          method: "POST",
          body: fd,
        });

        const failedItems = (res.items || []).filter((it) => it.status === "failed" || it.error_message);
        const failHtml = failedItems.length
          ? `<div style="margin-top:10px;font-size:12.5px;color:var(--red-700);"><strong>Chi tiết dòng lỗi:</strong><ul>${failedItems
              .slice(0, 5)
              .map((it) => `<li>Dòng ${escapeHtml(it.row || "?")}: ${escapeHtml(it.error_message || "Lỗi dữ liệu")}</li>`)
              .join("")}</ul></div>`
          : "";

        resultBox.classList.remove("hidden");
        resultBox.innerHTML = `
          <div><strong>Kết quả Import (${escapeHtml(res.total_rows)} dòng)</strong> • Tổng cước: <strong class="mono" style="color:var(--teal-700);">${escapeHtml(formatVnd(res.total_cost_vnd))}</strong></div>
          <div class="import-stats-grid">
            <div class="import-stat"><div class="import-stat-num" style="color:var(--green-600);">${escapeHtml(res.sent_count)}</div><div class="import-stat-lbl">Đã gửi</div></div>
            <div class="import-stat"><div class="import-stat-num" style="color:var(--amber-600);">${escapeHtml(res.duplicate_count)}</div><div class="import-stat-lbl">Trùng bỏ qua</div></div>
            <div class="import-stat"><div class="import-stat-num" style="color:var(--red-600);">${escapeHtml(res.failed_count)}</div><div class="import-stat-lbl">Lỗi</div></div>
            <div class="import-stat"><div class="import-stat-num mono">${escapeHtml(formatVnd(res.total_cost_vnd))}</div><div class="import-stat-lbl">Tổng cước</div></div>
          </div>
          ${failHtml}
        `;
        showToast(`Import hoàn tất: ${res.sent_count} đã gửi, ${res.duplicate_count} trùng, ${res.failed_count} lỗi.`, "success");
        loadZnsLogs();
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        setButtonLoading(importBtn, false);
      }
    });

    // Log filters
    document.getElementById("zns-filter-status").addEventListener("change", renderZnsLogsTable);
    document.getElementById("zns-filter-template").addEventListener("change", renderZnsLogsTable);
    document.getElementById("zns-search-input").addEventListener("input", renderZnsLogsTable);
  }

  /* ==================== 3. HANDOVER INBOX ==================== */
  function renderTicketList() {
    const listEl = document.getElementById("handover-list");
    const countEl = document.getElementById("handover-count-label");

    const filtered = state.handoverTickets.filter((t) => {
      if (state.handoverTypeFilter !== "all" && t.ticket_type !== state.handoverTypeFilter) return false;
      if (state.handoverStatusFilter !== "all" && t.status !== state.handoverStatusFilter) return false;
      return true;
    });

    countEl.textContent = `${filtered.length} phiếu hỗ trợ`;

    if (filtered.length === 0) {
      listEl.innerHTML = `
        <div class="empty-state">
          <div class="empty-icon">🎉</div>
          <h4>Không có phiếu nào trong mục này</h4>
          <p>Bạn có thể thử giả lập đánh giá 1–3 sao hoặc yêu cầu gặp CSKH tại mục Chatbot.</p>
          <button type="button" class="btn btn-outline btn-sm" id="btn-empty-goto-chatbot">Thử giả lập Chatbot</button>
        </div>`;
      const cta = document.getElementById("btn-empty-goto-chatbot");
      if (cta) cta.addEventListener("click", () => navigateTo("chatbot"));
      return;
    }

    listEl.innerHTML = filtered
      .map((t) => {
        const isUrgent = t.ticket_type === "low_rating" || t.priority === "high";
        const isActive = t.id === state.selectedTicketId;
        const starsHtml = t.rating_stars
          ? `<span class="badge badge-red-solid">${escapeHtml(t.rating_stars)}★ Khẩn</span>`
          : `<span class="badge badge-sky">CSKH</span>`;
        const statusBadge = t.status === "resolved"
          ? '<span class="badge badge-green">Đã xử lý</span>'
          : '<span class="badge badge-amber">Đang mở</span>';
        return `
          <button type="button" class="ticket-item ${isUrgent ? "ticket-urgent" : ""} ${isActive ? "active" : ""}" data-ticket-id="${escapeHtml(t.id)}">
            <div class="ticket-item-top">
              <span class="ticket-user">${escapeHtml(t.sender_name || t.zalo_user_id)}</span>
              ${starsHtml}
            </div>
            <div class="ticket-snippet">${escapeHtml(t.last_user_message || "(Không có nội dung)")}</div>
            <div class="ticket-meta">
              <span class="mono">${escapeHtml(formatVnDateTime(t.created_at_vn || t.created_at))}</span>
              ${statusBadge}
            </div>
          </button>`;
      })
      .join("");

    listEl.querySelectorAll(".ticket-item").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.selectedTicketId = Number(btn.dataset.ticketId);
        renderTicketList();
        renderTicketDetail();
      });
    });
  }

  function renderTicketDetail() {
    const panel = document.getElementById("handover-detail-panel");
    const ticket = state.handoverTickets.find((t) => t.id === state.selectedTicketId);

    if (!ticket) {
      panel.innerHTML = `
        <div class="empty-state">
          <div class="empty-icon">💬</div>
          <h4>Chọn một phiếu hỗ trợ để xem chi tiết</h4>
          <p>Nhấn vào yêu cầu CSKH hoặc cảnh báo đánh giá 1–3 sao bên trái để phản hồi trực tiếp qua Zalo OA.</p>
        </div>`;
      return;
    }

    const isLowRating = ticket.ticket_type === "low_rating";
    const isResolved = ticket.status === "resolved";
    const messages = Array.isArray(ticket.messages) ? ticket.messages : [];

    const historyHtml = messages.length
      ? messages
          .map((m) => {
            const isStaff = m.role === "staff" || m.sender === "staff" || m.from === "cskh";
            return `
              <div class="reply-bubble" style="${isStaff ? "" : "background:var(--bg-subtle);border-color:var(--border-color);"}">
                <div class="reply-meta">${escapeHtml(m.author || (isStaff ? "Nhân viên CSKH" : ticket.sender_name || "Bệnh nhân"))} • <span class="mono">${escapeHtml(formatVnDateTime(m.created_at_vn || m.created_at || ""))}</span></div>
                <div>${escapeHtml(m.text || m.message || "")}</div>
              </div>`;
          })
          .join("")
      : `<div class="ticket-message-box">${escapeHtml(ticket.last_user_message || "(Không có nội dung)")}</div>`;

    panel.innerHTML = `
      <div class="ticket-detail-header">
        <div>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <h3 class="card-title">${escapeHtml(ticket.sender_name || "Khách hàng Zalo")}</h3>
            ${isLowRating ? `<span class="badge badge-red-solid">🚨 Đánh giá ${escapeHtml(ticket.rating_stars || "1-3")}★</span>` : '<span class="badge badge-sky">Yêu cầu CSKH</span>'}
            ${isResolved ? '<span class="badge badge-green">Đã xử lý</span>' : '<span class="badge badge-amber">Đang mở</span>'}
          </div>
          <div class="small-muted mono" style="margin-top:4px;">User ID: ${escapeHtml(ticket.zalo_user_id)} • Tạo lúc: ${escapeHtml(formatVnDateTime(ticket.created_at_vn || ticket.created_at))}</div>
        </div>
        ${!isResolved ? '<button type="button" id="btn-resolve-ticket" class="btn btn-outline btn-sm">✅ Đánh dấu đã xử lý</button>' : ""}
      </div>

      ${ticket.resolution_note ? `<div class="alert-box alert-green"><span>✅</span><div><strong>Ghi chú xử lý:</strong> ${escapeHtml(ticket.resolution_note)}</div></div>` : ""}

      <div class="ticket-replies">${historyHtml}</div>

      ${
        !isResolved
          ? `
        <form id="handover-reply-form" class="form-stack" style="margin-top:auto;">
          <div class="form-group">
            <label for="handover-reply-text">Phản hồi bệnh nhân trực tiếp qua Zalo OA</label>
            <textarea id="handover-reply-text" rows="3" placeholder="Nhập nội dung hỗ trợ, xin lỗi hoặc hướng dẫn bệnh nhân..." required></textarea>
          </div>
          <div class="form-actions">
            <button type="submit" id="btn-send-handover-reply" class="btn btn-primary">
              <span class="btn-label">Gửi phản hồi qua OA</span>
            </button>
          </div>
        </form>`
          : ""
      }
    `;

    const replyForm = document.getElementById("handover-reply-form");
    if (replyForm) {
      replyForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const textEl = document.getElementById("handover-reply-text");
        const message = textEl.value.trim();
        if (!message) return;
        const btn = document.getElementById("btn-send-handover-reply");
        setButtonLoading(btn, true, "Đang gửi...");
        try {
          await apiRequest(`/api/handover/${ticket.id}/reply`, {
            method: "POST",
            body: { message },
          });
          textEl.value = "";
          showToast("Đã gửi phản hồi qua Zalo OA.", "success");
          await loadHandoverTickets();
        } catch (err) {
          showToast(err.message, "error");
        } finally {
          setButtonLoading(btn, false);
        }
      });
    }

    const resolveBtn = document.getElementById("btn-resolve-ticket");
    if (resolveBtn) {
      resolveBtn.addEventListener("click", async () => {
        setButtonLoading(resolveBtn, true, "Đang cập nhật...");
        try {
          await apiRequest(`/api/handover/${ticket.id}/resolve`, {
            method: "POST",
            body: { resolution_note: "CSKH đã liên hệ và hỗ trợ xong." },
          });
          showToast("Đã đánh dấu phiếu hỗ trợ hoàn tất.", "success");
          await loadHandoverTickets();
        } catch (err) {
          showToast(err.message, "error");
        } finally {
          setButtonLoading(resolveBtn, false);
        }
      });
    }
  }

  async function loadHandoverTickets() {
    hideErrorBanner("handover-error");
    const listEl = document.getElementById("handover-list");
    listEl.innerHTML = `<div style="padding:16px;"><div class="skeleton skeleton-line" style="width:90%;margin-bottom:10px;"></div><div class="skeleton skeleton-line" style="width:70%;"></div></div>`;
    try {
      const res = await apiRequest("/api/handover");
      state.handoverTickets = Array.isArray(res) ? res : (res.items || []);

      const openCount = state.handoverTickets.filter((t) => t.status === "open").length;
      const navBadge = document.getElementById("nav-handover-badge");
      if (navBadge) {
        navBadge.textContent = String(openCount);
        navBadge.classList.toggle("hidden", openCount <= 0);
      }

      if (state.selectedTicketId && !state.handoverTickets.some((t) => t.id === state.selectedTicketId)) {
        state.selectedTicketId = null;
      }
      renderTicketList();
      renderTicketDetail();
    } catch (err) {
      listEl.innerHTML = "";
      showErrorBanner("handover-error", err.message, loadHandoverTickets);
    }
  }

  function bindHandoverEvents() {
    document.querySelectorAll("#handover-type-filters .filter-pill").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#handover-type-filters .filter-pill").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.handoverTypeFilter = btn.dataset.type;
        renderTicketList();
      });
    });

    document.querySelectorAll("#handover-status-filters .filter-pill").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#handover-status-filters .filter-pill").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.handoverStatusFilter = btn.dataset.status;
        renderTicketList();
      });
    });
  }

  /* ==================== 4. FAQ & CHATBOT AI LOCAL (0đ) ==================== */
  async function loadAiLocalHealth() {
    const statusText = document.getElementById("ai-health-status-text");
    const providerEl = document.getElementById("ai-health-provider");
    statusText.textContent = "Đang kiểm tra kết nối AI Local nội viện...";
    try {
      const h = await apiRequest("/api/ai-local/health");
      const active = h.active_provider || "static_medical_fallback";
      if (active === "static_medical_fallback") {
        statusText.textContent = "Bảo mật nội viện • Đang bật chế độ Mẫu tĩnh y tế an toàn (0đ, không gọi Cloud AI)";
      } else {
        statusText.textContent = `Bảo mật nội viện • AI Local đang hoạt động (${active}) • 0 đ`;
      }
      const onlineList = (h.providers || []).filter((p) => p.reachable).map((p) => p.name);
      providerEl.textContent = onlineList.length ? `Online: ${onlineList.join(", ")}` : "Fallback: Static Template";
    } catch (_) {
      statusText.textContent = "Không kiểm tra được trạng thái AI Local — tự động dùng mẫu tĩnh an toàn (0đ).";
      providerEl.textContent = "Fallback an toàn";
    }
  }

  function renderFaqsList() {
    const listEl = document.getElementById("faq-list");
    const q = document.getElementById("faq-search-input").value.trim().toLowerCase();
    const admin = isAdmin();

    const filtered = state.faqs.filter((f) => {
      if (!q) return true;
      return (
        String(f.question || "").toLowerCase().includes(q) ||
        String(f.keywords || "").toLowerCase().includes(q) ||
        String(f.category || "").toLowerCase().includes(q) ||
        String(f.answer || "").toLowerCase().includes(q)
      );
    });

    if (filtered.length === 0) {
      listEl.innerHTML = `
        <div class="empty-state">
          <div class="empty-icon">📚</div>
          <h4>Chưa có câu hỏi FAQ nào</h4>
          <p>Thêm câu hỏi thường gặp để Chatbot trả lời tức thì 0đ cho bệnh nhân.</p>
        </div>`;
      return;
    }

    listEl.innerHTML = filtered
      .map((f) => {
        const kws = String(f.keywords || "")
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean);
        return `
          <div class="faq-item ${f.is_active ? "" : "faq-inactive"}">
            <div class="faq-item-header">
              <div>
                <span class="badge badge-teal" style="margin-bottom:4px;">${escapeHtml(f.category || "Chung")}</span>
                <div class="faq-q">${escapeHtml(f.question)}</div>
              </div>
              <span class="badge ${f.is_active ? "badge-green" : "badge-slate"}">${f.is_active ? "Đang bật" : "Đang tắt"}</span>
            </div>
            <div class="faq-a">${escapeHtml(f.answer)}</div>
            ${kws.length ? `<div class="faq-keywords">${kws.map((k) => `<span class="kw-tag">#${escapeHtml(k)}</span>`).join("")}</div>` : ""}
            <div class="faq-actions">
              <button type="button" class="btn btn-outline btn-xs" data-faq-toggle="${escapeHtml(f.id)}">${f.is_active ? "Tạm tắt" : "Bật lại"}</button>
              <button type="button" class="btn btn-outline btn-xs" data-faq-edit="${escapeHtml(f.id)}">Sửa</button>
              ${admin ? `<button type="button" class="btn btn-danger btn-xs" data-faq-delete="${escapeHtml(f.id)}">Xóa</button>` : ""}
            </div>
          </div>`;
      })
      .join("");

    listEl.querySelectorAll("[data-faq-edit]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const item = state.faqs.find((x) => x.id === Number(btn.dataset.faqEdit));
        if (item) openFaqModal(item);
      });
    });

    listEl.querySelectorAll("[data-faq-toggle]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const item = state.faqs.find((x) => x.id === Number(btn.dataset.faqToggle));
        if (!item) return;
        setButtonLoading(btn, true);
        try {
          await apiRequest(`/api/faqs/${item.id}`, {
            method: "PUT",
            body: { is_active: !item.is_active },
          });
          showToast(item.is_active ? "Đã tạm tắt FAQ." : "Đã kích hoạt FAQ.", "success");
          loadFaqs();
        } catch (err) {
          showToast(err.message, "error");
        } finally {
          setButtonLoading(btn, false);
        }
      });
    });

    listEl.querySelectorAll("[data-faq-delete]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = Number(btn.dataset.faqDelete);
        if (!window.confirm("Bạn có chắc muốn xóa FAQ này không?")) return;
        setButtonLoading(btn, true);
        try {
          await apiRequest(`/api/faqs/${id}`, { method: "DELETE" });
          showToast("Đã xóa FAQ.", "success");
          loadFaqs();
        } catch (err) {
          showToast(err.message, "error");
        } finally {
          setButtonLoading(btn, false);
        }
      });
    });
  }

  async function loadFaqs() {
    hideErrorBanner("faq-error");
    const listEl = document.getElementById("faq-list");
    listEl.innerHTML = `<div class="skeleton skeleton-line" style="width:100%;height:60px;"></div>`;
    try {
      const res = await apiRequest("/api/faqs");
      state.faqs = Array.isArray(res) ? res : (res.items || []);
      renderFaqsList();
    } catch (err) {
      listEl.innerHTML = "";
      showErrorBanner("faq-error", err.message, loadFaqs);
    }
  }

  function openFaqModal(item) {
    document.getElementById("faq-edit-id").value = item ? String(item.id) : "";
    document.getElementById("faq-modal-title").textContent = item ? "Chỉnh sửa FAQ" : "Thêm câu hỏi FAQ mới";
    document.getElementById("faq-question").value = item ? item.question : "";
    document.getElementById("faq-keywords").value = item ? item.keywords : "";
    document.getElementById("faq-category").value = item ? item.category : "Thông tin chung";
    document.getElementById("faq-answer").value = item ? item.answer : "";
    document.getElementById("faq-active").checked = item ? Boolean(item.is_active) : true;
    document.getElementById("faq-modal").classList.remove("hidden");
  }

  function closeFaqModal() {
    document.getElementById("faq-modal").classList.add("hidden");
  }

  function appendChatMessage(role, text, meta) {
    const viewport = document.getElementById("chat-messages");
    const wrap = document.createElement("div");
    wrap.className = `chat-msg ${role === "user" ? "chat-user" : "chat-bot"}`;

    let metaHtml = "";
    if (role === "bot" && meta) {
      const src = String(meta.source || "unknown").toLowerCase();
      let badgeClass = "badge-teal";
      let badgeLabel = src;
      if (src === "menu") { badgeClass = "badge-sky"; badgeLabel = "Menu nhanh"; }
      else if (src === "faq") { badgeClass = "badge-green"; badgeLabel = "Kho FAQ (0đ)"; }
      else if (src.startsWith("ai_local")) { badgeClass = "badge-green-solid"; badgeLabel = `AI Local 0đ (${src})`; }
      else if (src.includes("fallback")) { badgeClass = "badge-amber"; badgeLabel = "Mẫu tĩnh an toàn (0đ)"; }
      else if (src.includes("handover") || src.includes("rating")) { badgeClass = "badge-red"; badgeLabel = "Chuyển CSKH / Handover"; }

      metaHtml = `<div class="chat-meta">
        <span class="badge ${badgeClass}">${escapeHtml(badgeLabel)}</span>
        ${meta.handover_ticket_id ? `<span class="badge badge-red-solid">Ticket #${escapeHtml(meta.handover_ticket_id)}</span>` : ""}
        ${meta.created_at_vn ? `<span class="mono small-muted">${escapeHtml(meta.created_at_vn)}</span>` : ""}
      </div>`;
    }

    wrap.innerHTML = `<div class="chat-bubble">${metaHtml}<div>${escapeHtml(text)}</div></div>`;
    viewport.appendChild(wrap);
    viewport.scrollTop = viewport.scrollHeight;
  }

  async function runChatSimulation(text, ratingStars = null) {
    const userId = document.getElementById("sim-user-id").value.trim() || "zalo_demo_bn_01";
    const displayUserMsg = ratingStars ? `⭐ Đánh giá ${ratingStars} sao${text ? ": " + text : ""}` : text;
    appendChatMessage("user", displayUserMsg);

    const sendBtn = document.getElementById("btn-chat-sim-send");
    setButtonLoading(sendBtn, true);
    try {
      const res = await apiRequest("/api/chatbot/simulate", {
        method: "POST",
        body: {
          zalo_user_id: userId,
          sender_name: "Bệnh nhân Demo",
          text: text || "",
          rating_stars: ratingStars,
        },
      });
      appendChatMessage("bot", res.reply_text || "(Không có nội dung phản hồi)", res);
      if (res.handover_ticket_id) {
        showToast(`Đã tự động tạo phiếu Handover #${res.handover_ticket_id} trong Hộp thư CSKH!`, "warn");
      }
    } catch (err) {
      appendChatMessage("bot", `Lỗi giả lập: ${err.message}`, { source: "error" });
    } finally {
      setButtonLoading(sendBtn, false);
    }
  }

  function bindChatbotEvents() {
    document.getElementById("btn-check-ai-health").addEventListener("click", loadAiLocalHealth);
    document.getElementById("faq-search-input").addEventListener("input", renderFaqsList);
    document.getElementById("btn-open-faq-modal").addEventListener("click", () => openFaqModal(null));
    document.getElementById("btn-close-faq-modal").addEventListener("click", closeFaqModal);
    document.getElementById("btn-cancel-faq-modal").addEventListener("click", closeFaqModal);

    document.getElementById("faq-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const id = document.getElementById("faq-edit-id").value;
      const payload = {
        question: document.getElementById("faq-question").value.trim(),
        keywords: document.getElementById("faq-keywords").value.trim(),
        category: document.getElementById("faq-category").value.trim() || "Thông tin chung",
        answer: document.getElementById("faq-answer").value.trim(),
        is_active: document.getElementById("faq-active").checked,
      };
      if (!payload.question || !payload.answer) {
        showToast("Vui lòng nhập Câu hỏi và Nội dung trả lời.", "warn");
        return;
      }
      const btn = document.getElementById("btn-save-faq");
      setButtonLoading(btn, true, "Đang lưu...");
      try {
        if (id) {
          await apiRequest(`/api/faqs/${id}`, { method: "PUT", body: payload });
          showToast("Đã cập nhật FAQ.", "success");
        } else {
          await apiRequest("/api/faqs", { method: "POST", body: payload });
          showToast("Đã thêm FAQ mới.", "success");
        }
        closeFaqModal();
        loadFaqs();
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        setButtonLoading(btn, false);
      }
    });

    document.getElementById("chat-sim-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const input = document.getElementById("chat-sim-input");
      const text = input.value.trim();
      if (!text) return;
      input.value = "";
      runChatSimulation(text, null);
    });

    document.querySelectorAll("[data-sim-text]").forEach((btn) => {
      btn.addEventListener("click", () => runChatSimulation(btn.dataset.simText, null));
    });

    document.querySelectorAll("[data-sim-rating]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const stars = Number(btn.dataset.simRating);
        const note = stars <= 3 ? "Thời gian chờ khám hơi lâu, cần hỗ trợ thêm." : "Bác sĩ tư vấn rất tận tình.";
        runChatSimulation(note, stars);
      });
    });

    document.getElementById("btn-clear-chat").addEventListener("click", () => {
      document.getElementById("chat-messages").innerHTML = `
        <div class="chat-msg chat-bot">
          <div class="chat-bubble">
            <div class="chat-meta"><span class="badge badge-teal">Hệ thống</span></div>
            <div>Đã làm mới khung giả lập. Hãy nhập câu hỏi hoặc bấm nút gợi ý bên dưới.</div>
          </div>
        </div>`;
    });
  }

  /* ==================== 5. QR STANDEE, TAGS & OA STATUS ==================== */
  function renderQrStandeePreview(cfg) {
    if (!cfg) return;
    const headlineEl = document.getElementById("qr-standee-headline");
    const subtextEl = document.getElementById("qr-standee-subtext");
    const autoEl = document.getElementById("qr-auto-request");

    const headline = (headlineEl ? headlineEl.value.trim() : "") || cfg.qr_standee_headline || "";
    const subtext = (subtextEl ? subtextEl.value.trim() : "") || cfg.qr_standee_subtext || "";
    const autoOn = autoEl ? autoEl.checked : Boolean(cfg.auto_request_info_on_follow);

    const facEl = document.getElementById("qr-standee-facility");
    const headPrev = document.getElementById("qr-standee-headline-preview");
    const subPrev = document.getElementById("qr-standee-subtext-preview");
    const imgEl = document.getElementById("qr-preview-img");
    const linkEl = document.getElementById("qr-zalo-link");
    const hotEl = document.getElementById("qr-standee-hotline");
    const oaIdEl = document.getElementById("qr-standee-oa-id");
    const badgeEl = document.getElementById("qr-auto-badge");

    if (facEl) facEl.textContent = cfg.facility_name || cfg.oa_name || "Phòng khám";
    if (headPrev) headPrev.textContent = headline;
    if (subPrev) subPrev.textContent = subtext;
    if (imgEl && cfg.qr_svg_data_uri) imgEl.src = cfg.qr_svg_data_uri;
    if (linkEl) {
      linkEl.href = cfg.zalo_url || "#";
      linkEl.textContent = cfg.zalo_url || "";
    }
    if (hotEl) hotEl.textContent = cfg.hotline || "19001234";
    if (oaIdEl) oaIdEl.textContent = `OA: ${cfg.oa_id || ""}`;
    if (badgeEl) {
      badgeEl.className = autoOn ? "badge badge-green-solid" : "badge badge-amber-solid";
      badgeEl.textContent = autoOn ? "Tự động xin SĐT: BẬT" : "Tự động xin SĐT: TẮT";
    }
  }

  async function loadQrConfig() {
    hideErrorBanner("qr-config-error");
    try {
      const cfg = await apiRequest("/api/oa/qr-config");
      state.qrConfig = cfg;
      const autoEl = document.getElementById("qr-auto-request");
      const titleEl = document.getElementById("qr-req-title");
      const subEl = document.getElementById("qr-req-subtitle");
      const headEl = document.getElementById("qr-standee-headline");
      const stSubEl = document.getElementById("qr-standee-subtext");
      const updEl = document.getElementById("qr-config-updated");

      if (autoEl) autoEl.checked = Boolean(cfg.auto_request_info_on_follow);
      if (titleEl) titleEl.value = cfg.follow_request_title || "";
      if (subEl) subEl.value = cfg.follow_request_subtitle || "";
      if (headEl) headEl.value = cfg.qr_standee_headline || "";
      if (stSubEl) stSubEl.value = cfg.qr_standee_subtext || "";
      if (updEl) {
        updEl.textContent = cfg.updated_at_vn ? `Cập nhật: ${cfg.updated_at_vn}` : "";
      }

      const isAdmin = state.user && state.user.role === "admin";
      [autoEl, titleEl, subEl, headEl, stSubEl].forEach((el) => {
        if (el) el.disabled = !isAdmin;
      });

      renderQrStandeePreview(cfg);
    } catch (err) {
      showErrorBanner("qr-config-error", err.message, loadQrConfig);
    }
  }

  async function downloadQrFile(fmt) {
    const btnId = fmt === "svg" ? "btn-download-qr-svg" : "btn-download-qr-png";
    const btn = document.getElementById(btnId);
    setButtonLoading(btn, true, "Đang tạo...");
    try {
      const resp = await fetch(`/api/oa/qr-image?format=${encodeURIComponent(fmt)}&scale=12&download=true`, {
        headers: { Authorization: `Bearer ${state.token}` },
      });
      if (!resp.ok) {
        throw new Error(`Không thể tải mã QR (${resp.status}).`);
      }
      const blob = await resp.blob();
      const oaId = (state.qrConfig && state.qrConfig.oa_id) || "zalo-oa";
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `zalo-oa-qr-${oaId}.${fmt}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      showToast(`Đã tải mã QR (${fmt.toUpperCase()}) cho quầy tiếp đón.`, "success");
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setButtonLoading(btn, false);
    }
  }

  function printQrStandee() {
    const cfg = state.qrConfig;
    if (!cfg || !cfg.qr_svg_data_uri) {
      showToast("Chưa tải xong mã QR để in.", "warn");
      return;
    }
    const headline = (document.getElementById("qr-standee-headline").value.trim() || cfg.qr_standee_headline || "");
    const subtext = (document.getElementById("qr-standee-subtext").value.trim() || cfg.qr_standee_subtext || "");
    const printWin = window.open("", "_blank", "width=620,height=860");
    if (!printWin) {
      showToast("Trình duyệt đang chặn cửa sổ bật lên (popup). Hãy cho phép popup để in Standee.", "warn");
      return;
    }
    printWin.document.write(`<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8" />
<title>Standee QR Zalo OA — ${escapeHtml(cfg.facility_name || cfg.oa_name)}</title>
<style>
  @page { size: A5 portrait; margin: 10mm; }
  * { box-sizing: border-box; }
  body {
    margin: 0; padding: 0;
    font-family: 'Segoe UI', Arial, sans-serif;
    color: #0f172a; background: #ffffff;
    display: flex; justify-content: center; align-items: center; min-height: 100vh;
  }
  .sheet {
    width: 128mm; border: 2.5px solid #0f766e; border-radius: 16px;
    padding: 18px 20px; text-align: center;
    background: linear-gradient(180deg, #f0fdfa 0%, #ffffff 30%);
  }
  .pill {
    display: inline-block; padding: 5px 14px; border-radius: 999px;
    background: #0f766e; color: #fff; font-size: 12px; font-weight: 700;
  }
  h1 { font-size: 19px; margin: 10px 0 6px; line-height: 1.28; }
  .sub { font-size: 13px; color: #334155; margin: 0 0 14px; }
  .qr-box {
    display: inline-block; padding: 12px; background: #fff;
    border: 1.5px solid #cbd5e1; border-radius: 12px;
  }
  .qr-box img { width: 220px; height: 220px; display: block; }
  .url { margin: 8px 0 12px; font-family: Consolas, monospace; font-size: 12px; color: #0284c7; font-weight: 700; }
  ol {
    text-align: left; background: #f8fafc; border: 1px solid #e2e8f0;
    border-radius: 10px; padding: 10px 14px 10px 28px; font-size: 13px; line-height: 1.45; margin: 0 0 12px;
  }
  ol li + li { margin-top: 6px; }
  .foot {
    display: flex; justify-content: space-between; font-size: 12px; color: #475569;
    border-top: 1px dashed #94a3b8; padding-top: 10px;
  }
</style>
</head>
<body>
  <div class="sheet">
    <div class="pill">${escapeHtml(cfg.facility_name || cfg.oa_name)}</div>
    <h1>${escapeHtml(headline)}</h1>
    <p class="sub">${escapeHtml(subtext)}</p>
    <div class="qr-box"><img src="${cfg.qr_svg_data_uri}" alt="QR Zalo OA" /></div>
    <div class="url">${escapeHtml(cfg.zalo_url)}</div>
    <ol>
      <li><strong>Bước 1:</strong> Mở ứng dụng <strong>Zalo</strong>, quét mã QR và bấm <strong>Quan tâm</strong>.</li>
      <li><strong>Bước 2:</strong> Bấm <strong>Chia sẻ</strong> trên thẻ gửi về để xác nhận <strong>SĐT Zalo mặc định</strong> (không cần nhập tay).</li>
    </ol>
    <div class="foot">
      <span>Hotline: <strong>${escapeHtml(cfg.hotline || "")}</strong></span>
      <span>Zalo OA: <strong>${escapeHtml(cfg.oa_id || "")}</strong></span>
    </div>
  </div>
  <script>window.onload = function () { setTimeout(function () { window.print(); }, 200); };<\/script>
</body>
</html>`);
    printWin.document.close();
  }

  async function loadOaStatus() {
    hideErrorBanner("oa-status-error");
    const body = document.getElementById("oa-status-body");
    body.innerHTML = `<div class="skeleton skeleton-line" style="width:100%;height:80px;"></div>`;
    try {
      const s = await apiRequest("/api/oa/status");
      if (s.zalo_mode) updateModeUI(s.zalo_mode);

      const preflight = s.preflight || {};
      const tok = s.token || {};
      const missing = Array.isArray(preflight.missing_env)
        ? preflight.missing_env
        : Array.isArray(s.missing_production_env)
          ? s.missing_production_env
          : [];
      const isProdReady =
        preflight.ready_for_production !== undefined
          ? Boolean(preflight.ready_for_production)
          : s.production_ready !== undefined
            ? Boolean(s.production_ready)
            : missing.length === 0;

      const preflightHtml = isProdReady
        ? `<div class="alert-box alert-green"><span>✅</span><div><strong>Sẵn sàng vận hành Production</strong><p>Tất cả biến môi trường Zalo Developers và Template ZNS đã được cấu hình.</p></div></div>`
        : `<div class="alert-box alert-amber"><span>⚠️</span><div><strong>Pre-flight Production: Còn thiếu ${missing.length} biến trong <code>.env.local</code></strong><ul class="missing-env-list">${missing.map((k) => `<li>${escapeHtml(k)}</li>`).join("")}</ul></div></div>`;

      body.innerHTML = `
        <div class="kv-list">
          <div class="kv-key">Zalo OA ID</div>
          <div class="kv-val mono">${escapeHtml(s.oa_id || "251005438065116569")}</div>

          <div class="kv-key">Tên hiển thị OA</div>
          <div class="kv-val">${escapeHtml(s.oa_name || "Zalo OA Y Tế & Dược Phẩm")}</div>

          <div class="kv-key">Chế độ hiện tại</div>
          <div class="kv-val">${String(s.zalo_mode || "sandbox").toLowerCase() === "sandbox" ? '<span class="badge badge-amber-solid">SANDBOX MODE</span>' : '<span class="badge badge-green-solid">PRODUCTION</span>'}</div>

          <div class="kv-key">Trạng thái Token</div>
          <div class="kv-val"><span class="badge badge-teal">${escapeHtml(tok.status || s.token_status || s.status || "sandbox_active")}</span></div>

          <div class="kv-key">Access Token (đã che)</div>
          <div class="kv-val mono">${escapeHtml(tok.masked_access_token || s.masked_access_token || s.access_token_masked || "••••••••")}</div>

          <div class="kv-key">Hạn dùng Token</div>
          <div class="kv-val mono">${escapeHtml(formatVnDateTime(tok.expires_at_vn || s.expires_at_vn || s.expires_at))}</div>

          <div class="kv-key">Làm mới gần nhất</div>
          <div class="kv-val mono">${escapeHtml(formatVnDateTime(tok.last_refreshed_vn || s.last_refreshed_at_vn || s.last_refreshed_at))}</div>
        </div>
        ${preflightHtml}
      `;
    } catch (err) {
      body.innerHTML = "";
      showErrorBanner("oa-status-error", err.message, loadOaStatus);
    }
  }

  function renderTagsTable() {
    const tbody = document.getElementById("tags-tbody");
    const q = document.getElementById("tag-filter-input").value.trim().toLowerCase();

    const filtered = state.tags.filter((t) => {
      if (!q) return true;
      return (
        String(t.tag_name || "").toLowerCase().includes(q) ||
        String(t.zalo_user_id || "").toLowerCase().includes(q) ||
        String(t.customer_name || "").toLowerCase().includes(q) ||
        String(t.phone || "").toLowerCase().includes(q)
      );
    });

    if (filtered.length === 0) {
      tbody.innerHTML = `
        <tr>
          <td colspan="4">
            <div class="empty-state">
              <div class="empty-icon">🏷️</div>
              <h4>Chưa có Tag bệnh nhân nào</h4>
              <p>Gắn nhãn bệnh nhân (VD: VIP, Khám định kỳ) để dễ dàng phân nhóm CSKH.</p>
            </div>
          </td>
        </tr>`;
      return;
    }

    tbody.innerHTML = filtered
      .map(
        (t) => `
        <tr>
          <td>
            <div class="mono"><strong>${escapeHtml(t.zalo_user_id)}</strong></div>
            ${t.customer_name || t.phone ? `<div class="small-muted">${escapeHtml([t.customer_name, t.phone].filter(Boolean).join(" • "))}</div>` : ""}
          </td>
          <td><span class="badge badge-teal">${escapeHtml(t.tag_name)}</span></td>
          <td class="mono small-muted">${escapeHtml(formatVnDateTime(t.created_at_vn || t.created_at))}</td>
          <td class="text-right">
            <button type="button" class="btn btn-outline btn-xs" data-tag-delete="${escapeHtml(t.id)}">Gỡ tag</button>
          </td>
        </tr>`
      )
      .join("");

    tbody.querySelectorAll("[data-tag-delete]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = Number(btn.dataset.tagDelete);
        setButtonLoading(btn, true);
        try {
          await apiRequest(`/api/tags/${id}`, { method: "DELETE" });
          showToast("Đã gỡ Tag.", "success");
          loadTags();
        } catch (err) {
          showToast(err.message, "error");
        } finally {
          setButtonLoading(btn, false);
        }
      });
    });
  }

  async function loadTags() {
    hideErrorBanner("tags-error");
    const tbody = document.getElementById("tags-tbody");
    tbody.innerHTML = `<tr><td colspan="4"><div class="skeleton skeleton-line" style="width:100%;height:20px;"></div></td></tr>`;
    try {
      const res = await apiRequest("/api/tags");
      state.tags = Array.isArray(res) ? res : (res.items || []);
      renderTagsTable();
    } catch (err) {
      tbody.innerHTML = "";
      showErrorBanner("tags-error", err.message, loadTags);
    }
  }

  function bindOaAndTagEvents() {
    document.getElementById("btn-refresh-token").addEventListener("click", async () => {
      const btn = document.getElementById("btn-refresh-token");
      setButtonLoading(btn, true, "Đang làm mới...");
      try {
        await apiRequest("/api/oa/refresh-token", { method: "POST" });
        showToast("Đã làm mới Access Token OA thành công.", "success");
        loadOaStatus();
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        setButtonLoading(btn, false);
      }
    });

    document.querySelectorAll("[data-tag-preset]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.getElementById("tag-name-input").value = btn.dataset.tagPreset;
      });
    });

    document.getElementById("tag-add-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const userId = document.getElementById("tag-user-id").value.trim();
      const tagName = document.getElementById("tag-name-input").value.trim();
      if (!userId || !tagName) {
        showToast("Vui lòng nhập Zalo User ID và Tên Tag.", "warn");
        return;
      }
      const btn = document.getElementById("btn-add-tag");
      setButtonLoading(btn, true, "Đang gắn...");
      try {
        await apiRequest("/api/tags", {
          method: "POST",
          body: { zalo_user_id: userId, tag_name: tagName },
        });
        document.getElementById("tag-name-input").value = "";
        showToast(`Đã gắn tag "${tagName}" cho ${userId}.`, "success");
        loadTags();
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        setButtonLoading(btn, false);
      }
    });

    document.getElementById("tag-filter-input").addEventListener("input", renderTagsTable);

    // QR Standee Studio & Auto-request phone events
    ["qr-standee-headline", "qr-standee-subtext", "qr-auto-request"].forEach((id) => {
      const el = document.getElementById(id);
      if (el) {
        el.addEventListener("input", () => renderQrStandeePreview(state.qrConfig));
        el.addEventListener("change", () => renderQrStandeePreview(state.qrConfig));
      }
    });

    document.getElementById("btn-download-qr-png").addEventListener("click", () => downloadQrFile("png"));
    document.getElementById("btn-download-qr-svg").addEventListener("click", () => downloadQrFile("svg"));
    document.getElementById("btn-print-qr-standee").addEventListener("click", printQrStandee);
    document.getElementById("btn-copy-qr-link").addEventListener("click", async () => {
      const link = (state.qrConfig && state.qrConfig.zalo_url) || "";
      if (!link) return;
      try {
        await navigator.clipboard.writeText(link);
        showToast(`Đã sao chép link: ${link}`, "success");
      } catch (_e) {
        showToast(`Link OA: ${link}`, "info");
      }
    });

    document.getElementById("qr-config-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = document.getElementById("btn-save-qr-config");
      setButtonLoading(btn, true, "Đang lưu...");
      try {
        const updated = await apiRequest("/api/oa/qr-config", {
          method: "PUT",
          body: {
            auto_request_info_on_follow: document.getElementById("qr-auto-request").checked,
            follow_request_title: document.getElementById("qr-req-title").value.trim(),
            follow_request_subtitle: document.getElementById("qr-req-subtitle").value.trim(),
            qr_standee_headline: document.getElementById("qr-standee-headline").value.trim(),
            qr_standee_subtext: document.getElementById("qr-standee-subtext").value.trim(),
          },
        });
        state.qrConfig = updated;
        const updEl = document.getElementById("qr-config-updated");
        if (updEl && updated.updated_at_vn) updEl.textContent = `Cập nhật: ${updated.updated_at_vn}`;
        renderQrStandeePreview(updated);
        showToast("Đã lưu cấu hình QR Quầy & Tự động xin SĐT khi Quan tâm.", "success");
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        setButtonLoading(btn, false);
      }
    });

    document.getElementById("btn-sim-qr-follow").addEventListener("click", async () => {
      const btn = document.getElementById("btn-sim-qr-follow");
      const outEl = document.getElementById("qr-sim-result");
      const senderName = document.getElementById("qr-sim-name").value.trim() || "Khách hàng quét QR";
      const simulatePhone = document.getElementById("qr-sim-phone").value.trim() || null;
      setButtonLoading(btn, true, "Đang mô phỏng...");
      try {
        const res = await apiRequest("/api/oa/qr-simulate-follow", {
          method: "POST",
          body: { sender_name: senderName, simulate_phone: simulatePhone },
        });
        const s1 = res.step1_follow || {};
        const s2 = res.step2_share_phone || null;
        const reqSent = s1.auto_request_info && s1.request_info_send && s1.request_info_send.ok;
        outEl.classList.remove("hidden");
        outEl.innerHTML = `
          <div><strong>✅ Mô phỏng thành công lúc ${escapeHtml(s1.received_at_vn || "")}</strong> (User ID: <span class="mono">${escapeHtml(res.zalo_user_id)}</span>)</div>
          <ul>
            <li><strong>Bước 1 (Quan tâm OA):</strong> Đã gửi lời chào &amp; ghi nhận follower mới.</li>
            <li><strong>Thẻ xin SĐT Zalo (<code>request_user_info</code>):</strong> ${
              reqSent
                ? `Đã tự động gửi — <em>"${escapeHtml(s1.request_info_title || "")}"</em>`
                : s1.auto_request_info
                  ? `Gửi lỗi: ${escapeHtml((s1.request_info_send && s1.request_info_send.error_message) || "Không xác định")}`
                  : "Đang TẮT (không gửi tự động)."
            }</li>
            ${
              s2
                ? `<li><strong>Bước 2 (Khách bấm Chia sẻ SĐT):</strong> ${escapeHtml(s2.reply_text || "Đã nhận SĐT & ghép hồ sơ HIS.")}</li>`
                : `<li><strong>Bước 2:</strong> Nhập thêm SĐT thử nghiệm ở ô trên để mô phỏng luôn bước khách bấm "Chia sẻ".</li>`
            }
          </ul>
        `;
        showToast("Đã chạy mô phỏng luồng Quét QR → Quan tâm.", "success");
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        setButtonLoading(btn, false);
      }
    });
  }

  /* ==================== CUSTOM MONDAY-FIRST VN DATE PICKER ==================== */
  function renderDatePicker() {
    const labelEl = document.getElementById("dp-month-label");
    const gridEl = document.getElementById("dp-days-grid");
    const year = state.dpViewYear;
    const month = state.dpViewMonth;

    const mmStr = String(month + 1).padStart(2, "0");
    labelEl.textContent = `Tháng ${mmStr}/${year}`;

    const firstDay = new Date(year, month, 1);
    // Convert JS getDay() (0=Sun..6=Sat) to Monday-first offset (0=Mon..6=Sun)
    const startOffset = (firstDay.getDay() + 6) % 7;
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    const prevMonthDays = new Date(year, month, 0).getDate();

    const todayStr = formatVnDate(new Date());
    const selectedStr = state.dpTargetInput ? state.dpTargetInput.value.trim() : "";

    const cells = [];
    // Previous month trailing days
    for (let i = startOffset - 1; i >= 0; i--) {
      const d = prevMonthDays - i;
      cells.push({ day: d, other: true, dateStr: "" });
    }
    // Current month days
    for (let d = 1; d <= daysInMonth; d++) {
      const ddStr = String(d).padStart(2, "0");
      const dateStr = `${ddStr}/${mmStr}/${year}`;
      cells.push({ day: d, other: false, dateStr });
    }
    // Next month leading days to fill 35 or 42 cells
    const totalCells = cells.length <= 35 ? 35 : 42;
    let nextD = 1;
    while (cells.length < totalCells) {
      cells.push({ day: nextD++, other: true, dateStr: "" });
    }

    gridEl.innerHTML = cells
      .map((c) => {
        if (c.other) {
          return `<button type="button" class="dp-day dp-other" disabled>${c.day}</button>`;
        }
        const cls = ["dp-day"];
        if (c.dateStr === todayStr) cls.push("dp-today");
        if (c.dateStr === selectedStr) cls.push("dp-selected");
        return `<button type="button" class="${cls.join(" ")}" data-dp-date="${c.dateStr}">${c.day}</button>`;
      })
      .join("");

    gridEl.querySelectorAll("[data-dp-date]").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (state.dpTargetInput) {
          state.dpTargetInput.value = btn.dataset.dpDate;
        }
        closeDatePicker();
      });
    });
  }

  function openDatePickerFor(inputEl) {
    const popover = document.getElementById("vn-datepicker-popover");
    state.dpTargetInput = inputEl;

    const parsed = parseVnDate(inputEl.value) || new Date();
    state.dpViewYear = parsed.getFullYear();
    state.dpViewMonth = parsed.getMonth();
    renderDatePicker();

    const rect = inputEl.getBoundingClientRect();
    const popW = 280;
    const popH = 310;
    let left = rect.left;
    let top = rect.bottom + 6;
    if (left + popW > window.innerWidth - 12) left = Math.max(12, window.innerWidth - popW - 12);
    if (top + popH > window.innerHeight - 12) top = Math.max(12, rect.top - popH - 6);

    popover.style.left = `${left}px`;
    popover.style.top = `${top}px`;
    popover.classList.remove("hidden");
  }

  function closeDatePicker() {
    document.getElementById("vn-datepicker-popover").classList.add("hidden");
    state.dpTargetInput = null;
  }

  function bindDatePickerEvents() {
    document.querySelectorAll("[data-picker-target]").forEach((btn) => {
      const target = document.getElementById(btn.dataset.pickerTarget);
      if (!target) return;
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        openDatePickerFor(target);
      });
      target.addEventListener("click", (e) => {
        e.stopPropagation();
        openDatePickerFor(target);
      });
    });

    document.getElementById("dp-prev-month").addEventListener("click", (e) => {
      e.stopPropagation();
      state.dpViewMonth -= 1;
      if (state.dpViewMonth < 0) {
        state.dpViewMonth = 11;
        state.dpViewYear -= 1;
      }
      renderDatePicker();
    });

    document.getElementById("dp-next-month").addEventListener("click", (e) => {
      e.stopPropagation();
      state.dpViewMonth += 1;
      if (state.dpViewMonth > 11) {
        state.dpViewMonth = 0;
        state.dpViewYear += 1;
      }
      renderDatePicker();
    });

    document.getElementById("dp-today-btn").addEventListener("click", (e) => {
      e.stopPropagation();
      if (state.dpTargetInput) state.dpTargetInput.value = formatVnDate(new Date());
      closeDatePicker();
    });

    document.getElementById("dp-close-btn").addEventListener("click", closeDatePicker);

    document.addEventListener("click", (e) => {
      const pop = document.getElementById("vn-datepicker-popover");
      if (!pop.classList.contains("hidden") && !pop.contains(e.target)) {
        closeDatePicker();
      }
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        closeDatePicker();
        closeFaqModal();
      }
    });
  }

  /* ==================== LIVE VN CLOCK ==================== */
  function startVnClock() {
    const el = document.getElementById("vn-live-clock");
    if (!el) return;
    const tick = () => {
      el.textContent = formatVnDateTime(new Date());
    };
    tick();
    setInterval(tick, 1000);
  }

  /* ==================== BOOTSTRAP ==================== */
  document.addEventListener("DOMContentLoaded", () => {
    startVnClock();
    bindAuthEvents();
    bindNavEvents();
    bindOaDirectEvents();
    bindZnsEvents();
    bindHandoverEvents();
    bindChatbotEvents();
    bindOaAndTagEvents();
    bindDatePickerEvents();
    initAuth();
  });
})();
