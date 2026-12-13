document.addEventListener("DOMContentLoaded", () => {
  initIcons();
  initAuthHelpers();
  initWorkspace();
});

function initIcons() {
  if (window.lucide && typeof window.lucide.createIcons === "function") {
    window.lucide.createIcons();
  }
}

function initAuthHelpers() {
  document.querySelectorAll("[data-password-toggle]").forEach((button) => {
    button.addEventListener("click", () => {
      const targetId = button.getAttribute("data-password-toggle");
      const input = document.getElementById(targetId);
      if (!input) return;

      const isPassword = input.type === "password";
      input.type = isPassword ? "text" : "password";
      button.textContent = isPassword ? "Hide" : "Show";
      button.setAttribute("aria-pressed", String(isPassword));
    });
  });

  document.querySelectorAll("[data-alert-close]").forEach((button) => {
    button.addEventListener("click", () => {
      const alert = button.closest(".alert");
      if (!alert) return;
      alert.style.opacity = "0";
      alert.style.transform = "translateY(-4px)";
      window.setTimeout(() => alert.remove(), 160);
    });
  });

  const navToggle = document.querySelector("[data-nav-toggle]");
  const navMenu = document.querySelector("[data-nav-menu]");
  if (navToggle && navMenu) {
    navToggle.addEventListener("click", () => {
      const expanded = navMenu.classList.toggle("is-open");
      navToggle.setAttribute("aria-expanded", String(expanded));
    });
  }
}

function escapeHtml(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function getCsrfToken() {
  const meta = document.querySelector('meta[name="csrf-token"]');
  return meta ? meta.getAttribute("content") : "";
}

async function apiFetch(url, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = { ...(options.headers || {}) };

  if (method !== "GET" && method !== "HEAD") {
    headers["X-CSRFToken"] = getCsrfToken();
  }
  if (options.body !== undefined && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const response = await fetch(url, {
    ...options,
    method,
    headers,
    credentials: "same-origin",
  });

  let payload = {};
  try {
    payload = await response.json();
  } catch {
    payload = {};
  }

  if (!response.ok) {
    const err = new Error(payload.error || "Request failed.");
    err.status = response.status;
    err.errors = payload.errors || {};
    throw err;
  }

  return payload;
}

function showToast(message, type = "success") {
  const container = document.getElementById("toast-container");
  if (!container) return;

  const toast = document.createElement("div");
  toast.className = `toast toast-${type}`;
  toast.setAttribute("role", "status");
  toast.innerHTML = `
    <span>${escapeHtml(message)}</span>
    <button type="button" class="toast-close" aria-label="Close">&times;</button>
  `;

  toast.querySelector(".toast-close").addEventListener("click", () => toast.remove());
  container.appendChild(toast);

  window.setTimeout(() => {
    if (toast.isConnected) toast.remove();
  }, 4000);
}

function parseJsonScript(id, fallback = []) {
  const el = document.getElementById(id);
  if (!el) return fallback;
  try {
    return JSON.parse(el.textContent);
  } catch {
    return fallback;
  }
}

function formatDate(isoDate) {
  if (!isoDate) return "—";
  const parts = isoDate.split("-");
  if (parts.length !== 3) return isoDate;
  const d = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

function badgeClass(prefix, value) {
  return `${prefix}-${String(value || "").toLowerCase().replace(/\s+/g, "-")}`;
}

/* -------------------------------------------------------------------------
 * Workspace Controller
 * ---------------------------------------------------------------------- */
function initWorkspace() {
  // Every authenticated page has the app shell. Do not require data-workspace-page:
  // Dashboard uses data-dashboard-page, while Calendar/Progress use their own markers.
  const appShell = document.querySelector("[data-app-shell]");
  if (!appShell) return;

  const pageEl = document.querySelector("[data-workspace-page]");
  const pageType = pageEl?.getAttribute("data-workspace-page") ||
    (document.querySelector("[data-dashboard-page]") ? "dashboard" : "other");

  const state = {
    pageType,
    tasks: parseJsonScript("initial-tasks-data", []),
    categories: parseJsonScript("initial-categories-data", []),
    activeDetailTaskId: null,
  };

  // Shared task modals must be initialized on every authenticated page.
  initModals(state);

  if (pageType === "tasks") {
    initTasksPage(state);
  } else if (pageType === "board") {
    initBoardPage(state);
  } else if (pageType === "categories") {
    initCategoriesPage(state);
  } else if (pageType === "dashboard") {
    initDashboardTaskDetails(state);
  }
}

/* -------------------------------------------------------------------------
 * Modals & Confirmation Dialog
 * ---------------------------------------------------------------------- */
let confirmResolver = null;

function openModal(modalId) {
  const modal = document.getElementById(modalId);
  if (!modal) return;
  modal.hidden = false;
  document.body.style.overflow = "hidden";
  const firstInput = modal.querySelector("input:not([type=hidden]), textarea, select, button");
  if (firstInput) firstInput.focus();
  initIcons();
}

function closeModal(modalId) {
  const modal = document.getElementById(modalId);
  if (!modal) return;
  modal.hidden = true;
  const openAny = document.querySelector(".modal-backdrop:not([hidden])");
  if (!openAny) {
    document.body.style.overflow = "";
  }
}

function confirmAction({ title = "Confirm Action", message = "Are you sure?", confirmLabel = "Delete" }) {
  const titleEl = document.getElementById("confirm-modal-title");
  const msgEl = document.getElementById("confirm-modal-message");
  const acceptBtn = document.getElementById("confirm-modal-accept");

  titleEl.textContent = title;
  msgEl.textContent = message;
  acceptBtn.textContent = confirmLabel;
  openModal("confirm-modal");

  return new Promise((resolve) => {
    confirmResolver = resolve;
  });
}

function initModals(state) {
  document.querySelectorAll("[data-modal-close]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const modalId = btn.getAttribute("data-modal-close");
      closeModal(modalId);
      if (modalId === "confirm-modal" && confirmResolver) {
        confirmResolver(false);
        confirmResolver = null;
      }
    });
  });

  document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
    backdrop.addEventListener("click", (event) => {
      if (event.target === backdrop) {
        closeModal(backdrop.id);
        if (backdrop.id === "confirm-modal" && confirmResolver) {
          confirmResolver(false);
          confirmResolver = null;
        }
      }
    });
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      const openModals = Array.from(document.querySelectorAll(".modal-backdrop:not([hidden])"));
      const topModal = openModals[openModals.length - 1];
      if (topModal) {
        closeModal(topModal.id);
        if (topModal.id === "confirm-modal" && confirmResolver) {
          confirmResolver(false);
          confirmResolver = null;
        }
      }
    }
  });

  const confirmAccept = document.getElementById("confirm-modal-accept");
  if (confirmAccept) {
    confirmAccept.addEventListener("click", () => {
      closeModal("confirm-modal");
      if (confirmResolver) {
        confirmResolver(true);
        confirmResolver = null;
      }
    });
  }

  document.querySelectorAll("[data-open-task-modal]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const taskType = btn.getAttribute("data-default-type") || "general";
      openTaskFormModal(state, null, { task_type: taskType });
    });
  });

  // Inline quick category creation inside task modal
  const toggleInlineCatBtn = document.getElementById("toggle-inline-category");
  const inlineCatBox = document.getElementById("inline-category-box");
  const saveInlineCatBtn = document.getElementById("save-inline-category");

  if (toggleInlineCatBtn && inlineCatBox) {
    toggleInlineCatBtn.addEventListener("click", () => {
      inlineCatBox.hidden = !inlineCatBox.hidden;
      if (!inlineCatBox.hidden) {
        document.getElementById("inline-category-name").focus();
      }
    });
  }

  if (saveInlineCatBtn) {
    saveInlineCatBtn.addEventListener("click", async () => {
      const nameInput = document.getElementById("inline-category-name");
      const colorInput = document.getElementById("inline-category-color");
      const name = nameInput.value.trim();
      if (!name) {
        showToast("Please enter a category name.", "error");
        return;
      }
      saveInlineCatBtn.disabled = true;
      try {
        const res = await apiFetch("/api/categories", {
          method: "POST",
          body: JSON.stringify({ name, color: colorInput.value }),
        });
        const created = res.category;
        state.categories.push(created);
        syncCategoryDropdowns(state);
        document.getElementById("task-category-input").value = String(created.id);
        nameInput.value = "";
        inlineCatBox.hidden = true;
        showToast(`Category "${created.name}" created.`);
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        saveInlineCatBtn.disabled = false;
      }
    });
  }

  // Task Create/Edit Form submission
  const taskForm = document.getElementById("task-form");
  if (taskForm) {
    taskForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      clearFormErrors(taskForm);

      const taskId = document.getElementById("task-id-input").value;
      const submitBtn = document.getElementById("task-submit-btn");
      const rawMinutes = document.getElementById("task-duration-input").value.trim();
      const rawCategory = document.getElementById("task-category-input").value;

      const payload = {
        title: document.getElementById("task-title-input").value.trim(),
        description: document.getElementById("task-description-input").value.trim(),
        priority: document.getElementById("task-priority-input").value,
        status: document.getElementById("task-status-input").value,
        category_id: rawCategory ? Number(rawCategory) : null,
        start_date: document.getElementById("task-start-input").value || null,
        due_date: document.getElementById("task-due-input").value || null,
        estimated_minutes: rawMinutes ? Number(rawMinutes) : null,
        task_type: document.getElementById("task-type-input")?.value || "general",
        exam_time: document.getElementById("task-exam-time-input")?.value || "",
        exam_type: document.getElementById("task-exam-type-input")?.value || "",
        exam_location: document.getElementById("task-exam-location-input")?.value.trim() || "",
        syllabus: document.getElementById("task-syllabus-input")?.value.trim() || "",
        topic: document.getElementById("task-topic-input")?.value.trim() || "",
        study_goal: document.getElementById("task-study-goal-input")?.value.trim() || "",
        notes: document.getElementById("task-notes-input")?.value.trim() || "",
      };

      submitBtn.disabled = true;
      try {
        if (taskId) {
          const res = await apiFetch(`/api/tasks/${taskId}`, {
            method: "PUT",
            body: JSON.stringify(payload),
          });
          upsertTaskInState(state, res.task);
          showToast("Task updated.");
        } else {
          const res = await apiFetch("/api/tasks", {
            method: "POST",
            body: JSON.stringify(payload),
          });
          upsertTaskInState(state, res.task);
          showToast("Task created.");
        }
        closeModal("task-modal");
        if (document.querySelector("[data-dashboard-page], [data-calendar-page]")) {
          window.location.reload();
        }
        refreshCurrentPageView(state);
      } catch (err) {
        if (err.errors && Object.keys(err.errors).length > 0) {
          showFormErrors(taskForm, err.errors);
        } else {
          showToast(err.message, "error");
        }
      } finally {
        submitBtn.disabled = false;
      }
    });
  }

  // Subtask Add Form inside Task Detail Modal
  const subtaskForm = document.getElementById("subtask-add-form");
  if (subtaskForm) {
    subtaskForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const taskId = state.activeDetailTaskId;
      if (!taskId) return;

      const input = document.getElementById("subtask-title-input");
      const addBtn = document.getElementById("subtask-add-btn");
      const title = input.value.trim();
      if (!title) {
        showToast("Please enter a subtask title.", "error");
        return;
      }

      addBtn.disabled = true;
      try {
        await apiFetch(`/api/tasks/${taskId}/subtasks`, {
          method: "POST",
          body: JSON.stringify({ title }),
        });
        input.value = "";
        await reloadTaskDetail(state, taskId);
        showToast("Subtask added.");
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        addBtn.disabled = false;
      }
    });
  }

  const detailEditBtn = document.getElementById("detail-edit-btn");
  if (detailEditBtn) {
    detailEditBtn.addEventListener("click", () => {
      const task = state.tasks.find((t) => t.id === state.activeDetailTaskId);
      closeModal("task-detail-modal");
      if (task) openTaskFormModal(state, task);
    });
  }

  const detailDeleteBtn = document.getElementById("detail-delete-btn");
  if (detailDeleteBtn) {
    detailDeleteBtn.addEventListener("click", async () => {
      const task = state.tasks.find((t) => t.id === state.activeDetailTaskId);
      if (!task) return;
      const confirmed = await confirmAction({
        title: "Delete Task",
        message: `Are you sure you want to delete "${task.title}"? All subtasks will also be removed.`,
        confirmLabel: "Delete task",
      });
      if (!confirmed) return;

      try {
        await apiFetch(`/api/tasks/${task.id}`, { method: "DELETE" });
        state.tasks = state.tasks.filter((t) => t.id !== task.id);
        closeModal("task-detail-modal");
        showToast("Task deleted.");
        refreshCurrentPageView(state);
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  }
}

function clearFormErrors(form) {
  form.querySelectorAll("[data-field-error]").forEach((el) => {
    el.textContent = "";
    el.hidden = true;
  });
  form.querySelectorAll(".is-invalid").forEach((el) => el.classList.remove("is-invalid"));
}

function showFormErrors(form, errors) {
  Object.entries(errors).forEach(([field, msg]) => {
    const errEl = form.querySelector(`[data-field-error="${field}"]`);
    if (errEl) {
      errEl.textContent = msg;
      errEl.hidden = false;
    }
    const input = form.querySelector(`[name="${field}"]`);
    if (input) input.classList.add("is-invalid");
  });
}

function syncCategoryDropdowns(state) {
  const modalSelect = document.getElementById("task-category-input");
  const filterSelects = [
    document.getElementById("filter-category"),
    document.getElementById("board-filter-category"),
  ].filter(Boolean);

  if (modalSelect) {
    const currentVal = modalSelect.value;
    modalSelect.innerHTML = `<option value="">Uncategorized</option>`;
    state.categories.forEach((cat) => {
      const opt = document.createElement("option");
      opt.value = String(cat.id);
      opt.textContent = cat.name;
      modalSelect.appendChild(opt);
    });
    modalSelect.value = currentVal;
  }

  filterSelects.forEach((selectEl) => {
    const currentVal = selectEl.value;
    selectEl.innerHTML = `
      <option value="">All Categories</option>
      <option value="uncategorized">Uncategorized</option>
    `;
    state.categories.forEach((cat) => {
      const opt = document.createElement("option");
      opt.value = String(cat.id);
      opt.textContent = cat.name;
      selectEl.appendChild(opt);
    });
    selectEl.value = currentVal;
  });
}

function openTaskFormModal(state, task = null, defaults = {}) {
  const form = document.getElementById("task-form");
  clearFormErrors(form);
  document.getElementById("inline-category-box").hidden = true;

  const titleEl = document.getElementById("task-modal-title");
  const subtitleEl = document.getElementById("task-modal-subtitle");
  const submitLabel = document.querySelector("#task-submit-btn .btn-label");

  if (task) {
    titleEl.textContent = "Edit Task";
    subtitleEl.textContent = "Update task details, timeline, or status.";
    submitLabel.textContent = "Save changes";

    document.getElementById("task-id-input").value = String(task.id);
    document.getElementById("task-title-input").value = task.title || "";
    document.getElementById("task-description-input").value = task.description || "";
    document.getElementById("task-priority-input").value = task.priority || "Medium";
    document.getElementById("task-status-input").value = task.status || "To Do";
    document.getElementById("task-category-input").value = task.category_id ? String(task.category_id) : "";
    document.getElementById("task-start-input").value = task.start_date || "";
    document.getElementById("task-due-input").value = task.due_date || "";
    document.getElementById("task-duration-input").value = task.estimated_minutes || "";
  } else {
    titleEl.textContent = "Create Task";
    subtitleEl.textContent = "Add clear details, priority, timeline, and category.";
    submitLabel.textContent = "Create task";

    form.reset();
    document.getElementById("task-id-input").value = "";
    document.getElementById("task-priority-input").value = defaults.priority || "Medium";
    document.getElementById("task-status-input").value = defaults.status || "To Do";
    const typeInput = document.getElementById("task-type-input");
    if (typeInput) {
      typeInput.value = defaults.task_type || "general";
      typeInput.dispatchEvent(new Event("change", { bubbles: true }));
    }
  }

  openModal("task-modal");
}

async function openTaskDetailModal(state, taskId) {
  state.activeDetailTaskId = taskId;
  await reloadTaskDetail(state, taskId);
  openModal("task-detail-modal");
}

async function reloadTaskDetail(state, taskId) {
  const res = await apiFetch(`/api/tasks/${taskId}`);
  const task = res.task;
  upsertTaskInState(state, task);

  document.getElementById("detail-task-title").textContent = task.title;
  const descEl = document.getElementById("detail-task-description");
  descEl.textContent = task.description || "No description provided.";

  const badgesHtml = [
    `<span class="badge ${badgeClass("badge-priority", task.priority)}">${escapeHtml(task.priority)}</span>`,
    `<span class="badge ${badgeClass("badge-status", task.status)}">${escapeHtml(task.status)}</span>`,
    task.category
      ? `<span class="category-pill" style="--cat-color: ${escapeHtml(task.category.color)};"><span class="category-dot"></span>${escapeHtml(task.category.name)}</span>`
      : "",
  ].join("");
  document.getElementById("detail-badges").innerHTML = badgesHtml;

  const metaHtml = `
    <div class="detail-meta-item">
      <span class="detail-meta-label">Start date</span>
      <span class="detail-meta-value">${escapeHtml(formatDate(task.start_date))}</span>
    </div>
    <div class="detail-meta-item">
      <span class="detail-meta-label">Due date</span>
      <span class="detail-meta-value ${task.is_overdue ? "due-tag is-overdue" : ""}">
        ${escapeHtml(formatDate(task.due_date))}${task.is_overdue ? " (Overdue)" : ""}
      </span>
    </div>
    <div class="detail-meta-item">
      <span class="detail-meta-label">Estimated duration</span>
      <span class="detail-meta-value">${escapeHtml(task.formatted_duration || "—")}</span>
    </div>
    <div class="detail-meta-item">
      <span class="detail-meta-label">Created</span>
      <span class="detail-meta-value">${escapeHtml(task.created_at ? task.created_at.slice(0, 10) : "—")}</span>
    </div>
  `;
  document.getElementById("detail-meta-grid").innerHTML = metaHtml;

  renderSubtasksInDetail(state, task);
  refreshCurrentPageView(state, false);
}

function renderSubtasksInDetail(state, task) {
  const summaryEl = document.getElementById("detail-subtask-summary");
  const percentEl = document.getElementById("detail-subtask-percent");
  const fillEl = document.getElementById("detail-progress-fill");
  const listEl = document.getElementById("detail-subtask-list");

  const completed = task.subtask_completed || 0;
  const total = task.subtask_total || 0;
  const percent = task.subtask_progress || 0;

  summaryEl.textContent = `${completed} of ${total} completed`;
  percentEl.textContent = `${percent}%`;
  fillEl.style.width = `${percent}%`;

  if (!task.subtasks || task.subtasks.length === 0) {
    listEl.innerHTML = `<li class="kanban-empty-col">No subtasks yet. Break this task into smaller steps above.</li>`;
    return;
  }

  listEl.innerHTML = task.subtasks
    .map(
      (sub) => `
      <li class="subtask-item ${sub.is_completed ? "is-completed" : ""}" data-subtask-id="${sub.id}">
        <label class="subtask-check-label">
          <input type="checkbox" data-subtask-toggle="${sub.id}" ${sub.is_completed ? "checked" : ""} />
          <span class="subtask-title">${escapeHtml(sub.title)}</span>
        </label>
        <div class="subtask-item-actions">
          <button type="button" class="icon-btn" data-subtask-edit="${sub.id}" aria-label="Edit subtask">
            <i data-lucide="pencil" class="icon-sm"></i>
          </button>
          <button type="button" class="icon-btn icon-btn-danger" data-subtask-delete="${sub.id}" aria-label="Delete subtask">
            <i data-lucide="trash-2" class="icon-sm"></i>
          </button>
        </div>
      </li>
    `
    )
    .join("");

  listEl.querySelectorAll("[data-subtask-toggle]").forEach((checkbox) => {
    checkbox.addEventListener("change", async () => {
      const subId = checkbox.getAttribute("data-subtask-toggle");
      try {
        await apiFetch(`/api/subtasks/${subId}`, {
          method: "PATCH",
          body: JSON.stringify({ is_completed: checkbox.checked }),
        });
        await reloadTaskDetail(state, task.id);
      } catch (err) {
        checkbox.checked = !checkbox.checked;
        showToast(err.message, "error");
      }
    });
  });

  listEl.querySelectorAll("[data-subtask-edit]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const subId = Number(btn.getAttribute("data-subtask-edit"));
      const sub = task.subtasks.find((s) => s.id === subId);
      if (!sub) return;
      const li = btn.closest(".subtask-item");
      li.innerHTML = `
        <form class="subtask-add-form" style="width:100%;margin:0;">
          <input type="text" class="form-control" value="${escapeHtml(sub.title)}" maxlength="160" required />
          <button type="submit" class="btn btn-primary btn-sm">Save</button>
          <button type="button" class="btn btn-ghost btn-sm" data-cancel-sub-edit>Cancel</button>
        </form>
      `;
      const input = li.querySelector("input");
      input.focus();
      li.querySelector("[data-cancel-sub-edit]").addEventListener("click", () => renderSubtasksInDetail(state, task));
      li.querySelector("form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const newTitle = input.value.trim();
        if (!newTitle) return;
        try {
          await apiFetch(`/api/subtasks/${subId}`, {
            method: "PATCH",
            body: JSON.stringify({ title: newTitle }),
          });
          await reloadTaskDetail(state, task.id);
          showToast("Subtask updated.");
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });
  });

  listEl.querySelectorAll("[data-subtask-delete]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const subId = Number(btn.getAttribute("data-subtask-delete"));
      const sub = task.subtasks.find((s) => s.id === subId);
      const confirmed = await confirmAction({
        title: "Delete Subtask",
        message: `Remove "${sub ? sub.title : "this subtask"}"?`,
        confirmLabel: "Delete",
      });
      if (!confirmed) return;

      try {
        await apiFetch(`/api/subtasks/${subId}`, { method: "DELETE" });
        await reloadTaskDetail(state, task.id);
        showToast("Subtask deleted.");
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });

  initIcons();
}

function upsertTaskInState(state, task) {
  const index = state.tasks.findIndex((t) => t.id === task.id);
  if (index >= 0) {
    state.tasks[index] = task;
  } else {
    state.tasks.unshift(task);
  }
}

function refreshCurrentPageView(state, reloadDashboard = true) {
  if (state.pageType === "tasks") {
    fetchFilteredTasks(state);
  } else if (state.pageType === "board") {
    fetchFilteredBoardTasks(state);
  } else if (state.pageType === "dashboard" && reloadDashboard) {
    window.location.reload();
  }
}

/* -------------------------------------------------------------------------
 * Dashboard Page
 * ---------------------------------------------------------------------- */
function initDashboardTaskDetails(state) {
  document.querySelectorAll("[data-open-detail]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const taskId = Number(btn.getAttribute("data-open-detail"));
      openTaskDetailModal(state, taskId);
    });
  });
}

/* -------------------------------------------------------------------------
 * Tasks List Page
 * ---------------------------------------------------------------------- */
function initTasksPage(state) {
  const searchInput = document.getElementById("filter-search");
  const filterEls = [
    document.getElementById("filter-status"),
    document.getElementById("filter-priority"),
    document.getElementById("filter-category"),
    document.getElementById("filter-due"),
    document.getElementById("filter-sort"),
  ];
  const clearBtn = document.getElementById("clear-filters-btn");
  const filterForm = document.getElementById("task-filter-form");

  if (filterForm) {
    filterForm.addEventListener("submit", (e) => {
      e.preventDefault();
      fetchFilteredTasks(state);
    });
  }

  let debounceTimer = null;
  if (searchInput) {
    searchInput.addEventListener("input", () => {
      window.clearTimeout(debounceTimer);
      debounceTimer = window.setTimeout(() => fetchFilteredTasks(state), 240);
    });
  }

  filterEls.forEach((el) => {
    if (el) el.addEventListener("change", () => fetchFilteredTasks(state));
  });

  if (clearBtn) {
    clearBtn.addEventListener("click", () => {
      if (searchInput) searchInput.value = "";
      if (filterEls[0]) filterEls[0].value = "";
      if (filterEls[1]) filterEls[1].value = "";
      if (filterEls[2]) filterEls[2].value = "";
      if (filterEls[3]) filterEls[3].value = "";
      if (filterEls[4]) filterEls[4].value = "created_desc";
      fetchFilteredTasks(state);
    });
  }

  renderTaskList(state);
}

function getTasksFilterParams() {
  const params = new URLSearchParams();
  const q = (document.getElementById("filter-search")?.value || "").trim();
  const status = document.getElementById("filter-status")?.value || "";
  const priority = document.getElementById("filter-priority")?.value || "";
  const categoryId = document.getElementById("filter-category")?.value || "";
  const dueFilter = document.getElementById("filter-due")?.value || "";
  const sort = document.getElementById("filter-sort")?.value || "created_desc";

  if (q) params.set("q", q);
  if (status) params.set("status", status);
  if (priority) params.set("priority", priority);
  if (categoryId) params.set("category_id", categoryId);
  if (dueFilter) params.set("due_filter", dueFilter);
  if (sort && sort !== "created_desc") params.set("sort", sort);

  return params;
}

async function fetchFilteredTasks(state) {
  const loader = document.getElementById("tasks-loading-indicator");
  const params = getTasksFilterParams();
  const qs = params.toString();
  const newUrl = qs ? `${window.location.pathname}?${qs}` : window.location.pathname;
  window.history.replaceState({}, "", newUrl);

  if (loader) loader.hidden = false;
  try {
    const res = await apiFetch(`/api/tasks${qs ? `?${qs}` : ""}`);
    state.tasks = res.tasks;
    renderTaskList(state);
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    if (loader) loader.hidden = true;
  }
}

function renderTaskList(state) {
  const container = document.getElementById("task-list-container");
  const countLabel = document.getElementById("tasks-count-label");
  if (!container) return;

  const total = state.tasks.length;
  if (countLabel) {
    countLabel.textContent = `Showing ${total} task${total === 1 ? "" : "s"}`;
  }

  const hasFilters = getTasksFilterParams().toString().length > 0;

  if (total === 0) {
    container.innerHTML = `
      <div class="empty-state-box">
        <div class="empty-icon-wrap">
          <i data-lucide="check-square" class="icon-md"></i>
        </div>
        <h3>${hasFilters ? "No tasks match your filters" : "No tasks created yet"}</h3>
        <p>
          ${
            hasFilters
              ? "Try adjusting your search query or clearing active filters."
              : "Create your first task to start organizing priorities, deadlines, and subtasks."
          }
        </p>
        <div class="header-cta-group">
          ${
            hasFilters
              ? `<button type="button" class="btn btn-ghost btn-sm" id="empty-reset-filters">Clear filters</button>`
              : ""
          }
          <button type="button" class="btn btn-primary btn-sm" id="empty-create-task">
            <i data-lucide="plus" class="icon-sm"></i>
            <span>Create task</span>
          </button>
        </div>
      </div>
    `;
    const emptyCreate = document.getElementById("empty-create-task");
    if (emptyCreate) emptyCreate.addEventListener("click", () => openTaskFormModal(state, null));
    const emptyReset = document.getElementById("empty-reset-filters");
    if (emptyReset) emptyReset.addEventListener("click", () => document.getElementById("clear-filters-btn")?.click());
    initIcons();
    return;
  }

  container.innerHTML = state.tasks
    .map((task) => {
      const isCompleted = task.status === "Completed";
      const progressHtml =
        task.subtask_total > 0
          ? `
            <div class="task-progress-inline">
              <div class="progress-track" aria-hidden="true">
                <div class="progress-fill" style="width: ${task.subtask_progress}%;"></div>
              </div>
              <span class="progress-label">${task.subtask_completed}/${task.subtask_total} subtasks (${task.subtask_progress}%)</span>
            </div>
          `
          : "";

      return `
        <article class="task-card ${isCompleted ? "is-completed" : ""}" data-task-id="${task.id}">
          <div class="task-card-left">
            <button
              type="button"
              class="task-complete-toggle ${isCompleted ? "is-checked" : ""}"
              data-toggle-complete="${task.id}"
              aria-label="${isCompleted ? "Mark as To Do" : "Mark as Completed"}"
              title="${isCompleted ? "Mark as To Do" : "Mark as Completed"}"
            >
              ${isCompleted ? `<i data-lucide="check" class="icon-sm"></i>` : ""}
            </button>

            <div class="task-card-content">
              <button type="button" class="task-card-title-btn" data-open-detail="${task.id}">
                ${escapeHtml(task.title)}
              </button>
              ${task.description ? `<p class="task-card-desc">${escapeHtml(task.description)}</p>` : ""}

              <div class="task-meta-row">
                <span class="badge ${badgeClass("badge-priority", task.priority)}">${escapeHtml(task.priority)}</span>
                <span class="badge ${badgeClass("badge-status", task.status)}">${escapeHtml(task.status)}</span>
                ${
                  task.category
                    ? `<span class="category-pill" style="--cat-color: ${escapeHtml(task.category.color)};"><span class="category-dot"></span>${escapeHtml(task.category.name)}</span>`
                    : ""
                }
                ${
                  task.due_date
                    ? `<span class="due-tag ${task.is_overdue ? "is-overdue" : ""}">
                        <i data-lucide="calendar" class="icon-sm"></i>
                        Due ${escapeHtml(formatDate(task.due_date))}
                      </span>`
                    : ""
                }
                ${
                  task.formatted_duration
                    ? `<span class="due-tag"><i data-lucide="clock" class="icon-sm"></i>${escapeHtml(task.formatted_duration)}</span>`
                    : ""
                }
              </div>

              ${progressHtml}
            </div>
          </div>

          <div class="task-card-actions">
            <select
              class="form-control quick-status-select"
              data-quick-status="${task.id}"
              aria-label="Change status for ${escapeHtml(task.title)}"
            >
              <option value="To Do" ${task.status === "To Do" ? "selected" : ""}>To Do</option>
              <option value="In Progress" ${task.status === "In Progress" ? "selected" : ""}>In Progress</option>
              <option value="Completed" ${task.status === "Completed" ? "selected" : ""}>Completed</option>
            </select>

            <button type="button" class="icon-btn" data-open-detail="${task.id}" title="Subtasks & details" aria-label="View subtasks and details">
              <i data-lucide="list-checks" class="icon-sm"></i>
            </button>
            <button type="button" class="icon-btn" data-edit-task="${task.id}" title="Edit task" aria-label="Edit task">
              <i data-lucide="pencil" class="icon-sm"></i>
            </button>
            <button type="button" class="icon-btn icon-btn-danger" data-delete-task="${task.id}" title="Delete task" aria-label="Delete task">
              <i data-lucide="trash-2" class="icon-sm"></i>
            </button>
          </div>
        </article>
      `;
    })
    .join("");

  bindTaskActionEvents(container, state);
  initIcons();
}

function bindTaskActionEvents(rootEl, state) {
  rootEl.querySelectorAll("[data-open-detail]").forEach((btn) => {
    btn.addEventListener("click", () => {
      openTaskDetailModal(state, Number(btn.getAttribute("data-open-detail")));
    });
  });

  rootEl.querySelectorAll("[data-edit-task]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const taskId = Number(btn.getAttribute("data-edit-task"));
      const task = state.tasks.find((t) => t.id === taskId);
      if (task) openTaskFormModal(state, task);
    });
  });

  rootEl.querySelectorAll("[data-delete-task]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const taskId = Number(btn.getAttribute("data-delete-task"));
      const task = state.tasks.find((t) => t.id === taskId);
      if (!task) return;

      const confirmed = await confirmAction({
        title: "Delete Task",
        message: `Are you sure you want to delete "${task.title}"? This action cannot be undone.`,
        confirmLabel: "Delete task",
      });
      if (!confirmed) return;

      try {
        await apiFetch(`/api/tasks/${taskId}`, { method: "DELETE" });
        state.tasks = state.tasks.filter((t) => t.id !== taskId);
        showToast("Task deleted.");
        refreshCurrentPageView(state);
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });

  rootEl.querySelectorAll("[data-toggle-complete]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const taskId = Number(btn.getAttribute("data-toggle-complete"));
      const task = state.tasks.find((t) => t.id === taskId);
      if (!task) return;
      const nextStatus = task.status === "Completed" ? "To Do" : "Completed";
      await changeTaskStatus(state, taskId, nextStatus);
    });
  });

  rootEl.querySelectorAll("[data-quick-status]").forEach((select) => {
    select.addEventListener("change", async () => {
      const taskId = Number(select.getAttribute("data-quick-status"));
      await changeTaskStatus(state, taskId, select.value);
    });
  });
}

async function changeTaskStatus(state, taskId, newStatus) {
  try {
    const res = await apiFetch(`/api/tasks/${taskId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status: newStatus }),
    });
    upsertTaskInState(state, res.task);
    showToast(`Moved to ${newStatus}.`);
    refreshCurrentPageView(state);
  } catch (err) {
    showToast(err.message, "error");
    refreshCurrentPageView(state);
  }
}

/* -------------------------------------------------------------------------
 * Kanban Board Page
 * ---------------------------------------------------------------------- */
function initBoardPage(state) {
  const searchInput = document.getElementById("board-filter-search");
  const prioritySelect = document.getElementById("board-filter-priority");
  const categorySelect = document.getElementById("board-filter-category");
  const clearBtn = document.getElementById("board-clear-filters-btn");
  const boardForm = document.getElementById("board-filter-form");

  if (boardForm) {
    boardForm.addEventListener("submit", (e) => {
      e.preventDefault();
      fetchFilteredBoardTasks(state);
    });
  }

  let debounceTimer = null;
  if (searchInput) {
    searchInput.addEventListener("input", () => {
      window.clearTimeout(debounceTimer);
      debounceTimer = window.setTimeout(() => fetchFilteredBoardTasks(state), 240);
    });
  }

  [prioritySelect, categorySelect].forEach((el) => {
    if (el) el.addEventListener("change", () => fetchFilteredBoardTasks(state));
  });

  if (clearBtn) {
    clearBtn.addEventListener("click", () => {
      if (searchInput) searchInput.value = "";
      if (prioritySelect) prioritySelect.value = "";
      if (categorySelect) categorySelect.value = "";
      fetchFilteredBoardTasks(state);
    });
  }

  document.querySelectorAll("[data-quick-add-status]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const status = btn.getAttribute("data-quick-add-status");
      openTaskFormModal(state, null, { status });
    });
  });

  setupKanbanDropzones(state);
  renderKanbanBoard(state);
}

async function fetchFilteredBoardTasks(state) {
  const params = new URLSearchParams();
  const q = (document.getElementById("board-filter-search")?.value || "").trim();
  const priority = document.getElementById("board-filter-priority")?.value || "";
  const categoryId = document.getElementById("board-filter-category")?.value || "";

  if (q) params.set("q", q);
  if (priority) params.set("priority", priority);
  if (categoryId) params.set("category_id", categoryId);

  const qs = params.toString();
  const newUrl = qs ? `${window.location.pathname}?${qs}` : window.location.pathname;
  window.history.replaceState({}, "", newUrl);

  try {
    const res = await apiFetch(`/api/tasks${qs ? `?${qs}` : ""}`);
    state.tasks = res.tasks;
    renderKanbanBoard(state);
  } catch (err) {
    showToast(err.message, "error");
  }
}

let draggedTaskId = null;

function setupKanbanDropzones(state) {
  document.querySelectorAll("[data-kanban-column]").forEach((colEl) => {
    const targetStatus = colEl.getAttribute("data-kanban-column");

    colEl.addEventListener("dragover", (event) => {
      event.preventDefault();
      event.dataTransfer.dropEffect = "move";
      colEl.classList.add("is-drag-over");
    });

    colEl.addEventListener("dragenter", (event) => {
      event.preventDefault();
      colEl.classList.add("is-drag-over");
    });

    colEl.addEventListener("dragleave", (event) => {
      if (!colEl.contains(event.relatedTarget)) {
        colEl.classList.remove("is-drag-over");
      }
    });

    colEl.addEventListener("drop", async (event) => {
      event.preventDefault();
      colEl.classList.remove("is-drag-over");

      const idFromTransfer = Number(event.dataTransfer.getData("text/plain"));
      const taskId = idFromTransfer || draggedTaskId;
      if (!taskId) return;

      const task = state.tasks.find((t) => t.id === taskId);
      if (!task || task.status === targetStatus) return;

      const previousStatus = task.status;
      task.status = targetStatus;
      renderKanbanBoard(state);

      try {
        const res = await apiFetch(`/api/tasks/${taskId}/status`, {
          method: "PATCH",
          body: JSON.stringify({ status: targetStatus }),
        });
        upsertTaskInState(state, res.task);
        renderKanbanBoard(state);
        showToast(`Moved "${task.title}" to ${targetStatus}.`);
      } catch (err) {
        task.status = previousStatus;
        renderKanbanBoard(state);
        showToast(err.message, "error");
      }
    });
  });
}

function renderKanbanBoard(state) {
  const statuses = ["To Do", "In Progress", "Completed"];

  statuses.forEach((status) => {
    const dropzone = document.querySelector(`[data-dropzone="${status}"]`);
    const countBadge = document.querySelector(`[data-column-count="${status}"]`);
    if (!dropzone) return;

    const columnTasks = state.tasks.filter((t) => t.status === status);
    if (countBadge) countBadge.textContent = String(columnTasks.length);

    if (columnTasks.length === 0) {
      dropzone.innerHTML = `<div class="kanban-empty-col">No tasks in ${escapeHtml(status)}</div>`;
      return;
    }

    dropzone.innerHTML = columnTasks
      .map((task) => {
        const progressHtml =
          task.subtask_total > 0
            ? `
              <div class="task-progress-inline">
                <div class="progress-track" aria-hidden="true">
                  <div class="progress-fill" style="width: ${task.subtask_progress}%;"></div>
                </div>
                <span class="progress-label">${task.subtask_completed}/${task.subtask_total}</span>
              </div>
            `
            : "";

        return `
          <article class="kanban-card" draggable="true" data-kanban-card="${task.id}">
            <div class="kanban-card-top">
              <button type="button" class="kanban-card-title" data-open-detail="${task.id}">
                ${escapeHtml(task.title)}
              </button>
              <button type="button" class="icon-btn" data-edit-task="${task.id}" aria-label="Edit ${escapeHtml(task.title)}">
                <i data-lucide="pencil" class="icon-sm"></i>
              </button>
            </div>

            <div class="badge-row">
              <span class="badge ${badgeClass("badge-priority", task.priority)}">${escapeHtml(task.priority)}</span>
              ${
                task.category
                  ? `<span class="category-pill" style="--cat-color: ${escapeHtml(task.category.color)};"><span class="category-dot"></span>${escapeHtml(task.category.name)}</span>`
                  : ""
              }
            </div>

            ${progressHtml}

            <div class="kanban-card-footer">
              <span class="due-tag ${task.is_overdue ? "is-overdue" : ""}">
                ${task.due_date ? escapeHtml(formatDate(task.due_date)) : "No due date"}
              </span>
              <select
                class="form-control quick-status-select"
                data-quick-status="${task.id}"
                aria-label="Move ${escapeHtml(task.title)} to column"
              >
                <option value="To Do" ${task.status === "To Do" ? "selected" : ""}>To Do</option>
                <option value="In Progress" ${task.status === "In Progress" ? "selected" : ""}>In Progress</option>
                <option value="Completed" ${task.status === "Completed" ? "selected" : ""}>Completed</option>
              </select>
            </div>
          </article>
        `;
      })
      .join("");

    dropzone.querySelectorAll("[data-kanban-card]").forEach((card) => {
      const id = Number(card.getAttribute("data-kanban-card"));
      card.addEventListener("dragstart", (event) => {
        draggedTaskId = id;
        card.classList.add("is-dragging");
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData("text/plain", String(id));
      });
      card.addEventListener("dragend", () => {
        draggedTaskId = null;
        card.classList.remove("is-dragging");
        document.querySelectorAll(".kanban-column.is-drag-over").forEach((c) => c.classList.remove("is-drag-over"));
      });
    });

    bindTaskActionEvents(dropzone, state);
  });

  initIcons();
}

/* -------------------------------------------------------------------------
 * Categories Page
 * ---------------------------------------------------------------------- */
function initCategoriesPage(state) {
  const createForm = document.getElementById("category-create-form");
  const colorInput = document.getElementById("category-color-input");
  const swatchPicker = document.getElementById("category-swatch-picker");
  const editForm = document.getElementById("category-edit-form");

  if (swatchPicker && colorInput) {
    swatchPicker.querySelectorAll("[data-swatch-color]").forEach((btn) => {
      btn.addEventListener("click", () => {
        swatchPicker.querySelectorAll(".swatch-btn").forEach((b) => b.classList.remove("is-selected"));
        btn.classList.add("is-selected");
        colorInput.value = btn.getAttribute("data-swatch-color");
      });
    });

    colorInput.addEventListener("input", () => {
      swatchPicker.querySelectorAll(".swatch-btn").forEach((b) => b.classList.remove("is-selected"));
    });
  }

  if (createForm) {
    createForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const nameInput = document.getElementById("category-name-input");
      const nameErr = createForm.querySelector('[data-cat-error="name"]');
      if (nameErr) nameErr.hidden = true;

      const submitBtn = document.getElementById("category-create-btn");
      submitBtn.disabled = true;
      try {
        const res = await apiFetch("/api/categories", {
          method: "POST",
          body: JSON.stringify({
            name: nameInput.value.trim(),
            color: colorInput.value,
          }),
        });
        state.categories.push(res.category);
        state.categories.sort((a, b) => a.name.localeCompare(b.name));
        syncCategoryDropdowns(state);
        nameInput.value = "";
        renderCategoriesList(state);
        showToast(`Category "${res.category.name}" created.`);
      } catch (err) {
        if (err.errors && err.errors.name && nameErr) {
          nameErr.textContent = err.errors.name;
          nameErr.hidden = false;
        } else {
          showToast(err.message, "error");
        }
      } finally {
        submitBtn.disabled = false;
      }
    });
  }

  if (editForm) {
    editForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const catId = Number(document.getElementById("edit-category-id").value);
      const nameInput = document.getElementById("edit-category-name");
      const colorEdit = document.getElementById("edit-category-color");
      const errEl = editForm.querySelector('[data-edit-cat-error="name"]');
      if (errEl) errEl.hidden = true;

      const submitBtn = document.getElementById("category-edit-submit");
      submitBtn.disabled = true;
      try {
        const res = await apiFetch(`/api/categories/${catId}`, {
          method: "PUT",
          body: JSON.stringify({
            name: nameInput.value.trim(),
            color: colorEdit.value,
          }),
        });
        const idx = state.categories.findIndex((c) => c.id === catId);
        if (idx >= 0) state.categories[idx] = res.category;
        syncCategoryDropdowns(state);
        renderCategoriesList(state);
        closeModal("category-edit-modal");
        showToast("Category updated.");
      } catch (err) {
        if (err.errors && err.errors.name && errEl) {
          errEl.textContent = err.errors.name;
          errEl.hidden = false;
        } else {
          showToast(err.message, "error");
        }
      } finally {
        submitBtn.disabled = false;
      }
    });
  }

  renderCategoriesList(state);
}

function renderCategoriesList(state) {
  const container = document.getElementById("categories-list-container");
  const totalBadge = document.getElementById("categories-total-badge");
  if (!container) return;

  if (totalBadge) {
    totalBadge.textContent = `${state.categories.length} total`;
  }

  if (state.categories.length === 0) {
    container.innerHTML = `
      <div class="empty-state-box">
        <div class="empty-icon-wrap">
          <i data-lucide="tags" class="icon-md"></i>
        </div>
        <h3>No custom categories yet</h3>
        <p>Create your first category on the left to label and filter your tasks.</p>
      </div>
    `;
    initIcons();
    return;
  }

  container.innerHTML = state.categories
    .map(
      (cat) => `
      <div class="category-row" data-category-row="${cat.id}">
        <div class="category-row-info">
          <span class="category-swatch" style="background-color: ${escapeHtml(cat.color)}; width: 14px; height: 14px;"></span>
          <div>
            <div class="category-row-name">${escapeHtml(cat.name)}</div>
            <div class="section-subheading">${cat.task_count || 0} task${cat.task_count === 1 ? "" : "s"}</div>
          </div>
        </div>

        <div class="category-row-actions">
          <a href="/tasks?category_id=${cat.id}" class="btn btn-ghost btn-sm">View tasks</a>
          <button type="button" class="icon-btn" data-edit-category="${cat.id}" aria-label="Edit ${escapeHtml(cat.name)}">
            <i data-lucide="pencil" class="icon-sm"></i>
          </button>
          <button type="button" class="icon-btn icon-btn-danger" data-delete-category="${cat.id}" aria-label="Delete ${escapeHtml(cat.name)}">
            <i data-lucide="trash-2" class="icon-sm"></i>
          </button>
        </div>
      </div>
    `
    )
    .join("");

  container.querySelectorAll("[data-edit-category]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const catId = Number(btn.getAttribute("data-edit-category"));
      const cat = state.categories.find((c) => c.id === catId);
      if (!cat) return;
      document.getElementById("edit-category-id").value = String(cat.id);
      document.getElementById("edit-category-name").value = cat.name;
      document.getElementById("edit-category-color").value = cat.color;
      openModal("category-edit-modal");
    });
  });

  container.querySelectorAll("[data-delete-category]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const catId = Number(btn.getAttribute("data-delete-category"));
      const cat = state.categories.find((c) => c.id === catId);
      if (!cat) return;

      const confirmed = await confirmAction({
        title: "Delete Category",
        message: `Delete "${cat.name}"? Tasks assigned to this category will not be deleted and will become uncategorized.`,
        confirmLabel: "Delete category",
      });
      if (!confirmed) return;

      try {
        await apiFetch(`/api/categories/${catId}`, { method: "DELETE" });
        state.categories = state.categories.filter((c) => c.id !== catId);
        syncCategoryDropdowns(state);
        renderCategoriesList(state);
        showToast("Category deleted.");
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });

  initIcons();
}


/* ==========================================================================
   Phase 3: Sidebar, Dashboard Charts, Quick Status & Interactive Calendar
   ========================================================================== */

document.addEventListener("DOMContentLoaded", () => {
  initSidebarNavigation();
  initDashboardPage();
  initCalendarPage();
});

function initSidebarNavigation() {
  const shell = document.querySelector("[data-app-shell]");
  if (!shell) return;

  const collapseBtn = document.querySelector("[data-sidebar-collapse]");
  const mobileToggle = document.querySelector("[data-mobile-sidebar-toggle]");
  const backdrop = document.querySelector("[data-sidebar-backdrop]");

  if (localStorage.getItem("taskora_sidebar_collapsed") === "true") {
    shell.classList.add("is-collapsed");
  }

  if (collapseBtn) {
    collapseBtn.addEventListener("click", () => {
      shell.classList.toggle("is-collapsed");
      localStorage.setItem(
        "taskora_sidebar_collapsed",
        shell.classList.contains("is-collapsed") ? "true" : "false"
      );
    });
  }

  const closeMobile = () => {
    shell.classList.remove("is-mobile-open");
    if (backdrop) backdrop.hidden = true;
  };

  if (mobileToggle) {
    mobileToggle.addEventListener("click", () => {
      const opening = !shell.classList.contains("is-mobile-open");
      shell.classList.toggle("is-mobile-open", opening);
      if (backdrop) backdrop.hidden = !opening;
    });
  }

  if (backdrop) {
    backdrop.addEventListener("click", closeMobile);
  }
}

function initDashboardPage() {
  const page = document.querySelector("[data-dashboard-page]");
  if (!page) return;

  // Quick status update on Today's Tasks
  page.querySelectorAll("[data-quick-status]").forEach((select) => {
    select.addEventListener("change", async () => {
      const taskId = select.getAttribute("data-quick-status");
      const newStatus = select.value;
      const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";
      try {
        const res = await fetch(`/api/tasks/${taskId}/status`, {
          method: "PATCH",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": csrfToken,
          },
          body: JSON.stringify({ status: newStatus }),
        });
        if (!res.ok) throw new Error("Failed to update status.");
        window.location.reload();
      } catch (err) {
        console.error(err);
      }
    });
  });

  // Chart.js Productivity Overview
  const chartDataEl = document.getElementById("dashboard-charts-data");
  if (!chartDataEl || typeof Chart === "undefined") return;

  let chartData;
  try {
    chartData = JSON.parse(chartDataEl.textContent || "{}");
  } catch {
    return;
  }

  const weeklyCanvas = document.getElementById("weeklyCompletionChart");
  if (weeklyCanvas && chartData.weekly_completion) {
    new Chart(weeklyCanvas, {
      type: "bar",
      data: {
        labels: chartData.weekly_completion.labels,
        datasets: [
          {
            label: "Completed Tasks",
            data: chartData.weekly_completion.counts,
            backgroundColor: "#7667E8",
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          y: { beginAtZero: true, ticks: { precision: 0 } },
        },
      },
    });
  }

  const statusCanvas = document.getElementById("statusDistributionChart");
  if (statusCanvas && chartData.status_distribution) {
    new Chart(statusCanvas, {
      type: "doughnut",
      data: {
        labels: chartData.status_distribution.labels,
        datasets: [
          {
            data: chartData.status_distribution.counts,
            backgroundColor: ["#5B8DEF", "#7667E8", "#20B486"],
            borderWidth: 0,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "65%",
        plugins: {
          legend: { position: "bottom" },
        },
      },
    });
  }

  const priorityCanvas = document.getElementById("priorityDistributionChart");
  if (priorityCanvas && chartData.priority_distribution) {
    new Chart(priorityCanvas, {
      type: "bar",
      data: {
        labels: chartData.priority_distribution.labels,
        datasets: [
          {
            label: "Tasks",
            data: chartData.priority_distribution.counts,
            backgroundColor: ["#5B8DEF", "#7667E8", "#F59E0B", "#DC2626"],
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          y: { beginAtZero: true, ticks: { precision: 0 } },
        },
      },
    });
  }
}

function initCalendarPage() {
  const page = document.querySelector("[data-calendar-page]");
  if (!page) return;

  const gridEl = page.querySelector("[data-cal-grid]");
  const labelEl = page.querySelector("[data-cal-label]");
  const todayIso = page.getAttribute("data-today") || new Date().toISOString().slice(0, 10);
  const tasksEl = document.getElementById("initial-tasks-data");
  let allTasks = [];
  try {
    allTasks = JSON.parse(tasksEl?.textContent || "[]");
  } catch {
    allTasks = [];
  }

  let currentView = "month";
  let anchorDate = new Date(`${todayIso}T00:00:00`);
  let statusFilter = "";
  let categoryFilter = "";

  const toIso = (d) => {
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return `${y}-${m}-${day}`;
  };

  const getFilteredTasks = () =>
    allTasks.filter((t) => {
      if (!t.due_date) return false;
      if (statusFilter && t.status !== statusFilter) return false;
      if (categoryFilter && String(t.category_id || "") !== String(categoryFilter)) return false;
      return true;
    });

  const renderTaskPill = (task) => {
    const pClass = `priority-${(task.priority || "medium").toLowerCase()}`;
    const doneClass = task.status === "Completed" ? "is-completed" : "";
    return `
      <button type="button" class="cal-task-pill ${doneClass}" data-open-detail="${task.id}" title="${task.title}">
        <span class="priority-dot ${pClass}"></span>
        <span class="cal-task-pill-text">${task.title}</span>
      </button>
    `;
  };

  const render = () => {
    const tasks = getFilteredTasks();
    const byDate = {};
    tasks.forEach((t) => {
      if (!byDate[t.due_date]) byDate[t.due_date] = [];
      byDate[t.due_date].push(t);
    });

    if (currentView === "month") {
      const year = anchorDate.getFullYear();
      const month = anchorDate.getMonth();
      labelEl.textContent = anchorDate.toLocaleDateString(undefined, { month: "long", year: "numeric" });

      const firstDay = new Date(year, month, 1);
      const startOffset = firstDay.getDay();
      const startDate = new Date(year, month, 1 - startOffset);

      const weekdays = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
      let html = '<div class="cal-month-grid">';
      weekdays.forEach((w) => {
        html += `<div class="cal-weekday-head">${w}</div>`;
      });

      for (let i = 0; i < 42; i++) {
        const cellDate = new Date(startDate);
        cellDate.setDate(startDate.getDate() + i);
        const iso = toIso(cellDate);
        const isOutside = cellDate.getMonth() !== month;
        const isToday = iso === todayIso;
        const dayTasks = byDate[iso] || [];
        html += `
          <div class="cal-day-cell ${isOutside ? "is-outside" : ""} ${isToday ? "is-today" : ""}">
            <span class="cal-day-num">${cellDate.getDate()}</span>
            ${dayTasks.map(renderTaskPill).join("")}
          </div>
        `;
      }
      html += "</div>";
      gridEl.innerHTML = html;
    } else if (currentView === "week") {
      const startOfWeek = new Date(anchorDate);
      startOfWeek.setDate(anchorDate.getDate() - anchorDate.getDay());
      const endOfWeek = new Date(startOfWeek);
      endOfWeek.setDate(startOfWeek.getDate() + 6);
      labelEl.textContent = `${startOfWeek.toLocaleDateString(undefined, { month: "short", day: "numeric" })} – ${endOfWeek.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" })}`;

      let html = '<div class="cal-week-grid">';
      for (let i = 0; i < 7; i++) {
        const d = new Date(startOfWeek);
        d.setDate(startOfWeek.getDate() + i);
        const iso = toIso(d);
        const isToday = iso === todayIso;
        const dayTasks = byDate[iso] || [];
        html += `
          <div class="cal-week-col ${isToday ? "is-today" : ""}">
            <div class="cal-week-head">${d.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" })}</div>
            ${dayTasks.length ? dayTasks.map(renderTaskPill).join("") : '<span class="panel-subtitle">No tasks</span>'}
          </div>
        `;
      }
      html += "</div>";
      gridEl.innerHTML = html;
    } else {
      const iso = toIso(anchorDate);
      labelEl.textContent = anchorDate.toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric", year: "numeric" });
      const dayTasks = byDate[iso] || [];
      gridEl.innerHTML = `
        <div class="cal-day-view">
          ${dayTasks.length ? dayTasks.map(renderTaskPill).join("") : '<div class="empty-state-compact"><p>No tasks due on this day.</p></div>'}
        </div>
      `;
    }
  };

  page.querySelectorAll("[data-cal-view]").forEach((btn) => {
    btn.addEventListener("click", () => {
      page.querySelectorAll("[data-cal-view]").forEach((b) => b.classList.remove("is-active"));
      btn.classList.add("is-active");
      currentView = btn.getAttribute("data-cal-view");
      render();
    });
  });

  page.querySelector("[data-cal-prev]")?.addEventListener("click", () => {
    if (currentView === "month") anchorDate.setMonth(anchorDate.getMonth() - 1);
    else if (currentView === "week") anchorDate.setDate(anchorDate.getDate() - 7);
    else anchorDate.setDate(anchorDate.getDate() - 1);
    render();
  });

  page.querySelector("[data-cal-next]")?.addEventListener("click", () => {
    if (currentView === "month") anchorDate.setMonth(anchorDate.getMonth() + 1);
    else if (currentView === "week") anchorDate.setDate(anchorDate.getDate() + 7);
    else anchorDate.setDate(anchorDate.getDate() + 1);
    render();
  });

  page.querySelector("[data-cal-today]")?.addEventListener("click", () => {
    anchorDate = new Date(`${todayIso}T00:00:00`);
    render();
  });

  page.querySelector('[data-cal-filter="status"]')?.addEventListener("change", (e) => {
    statusFilter = e.target.value;
    render();
  });

  page.querySelector('[data-cal-filter="category"]')?.addEventListener("change", (e) => {
    categoryFilter = e.target.value;
    render();
  });

  render();
}


function applyThemePreference(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  let resolved = theme;
  if (theme === "system") {
    resolved =
      window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches
        ? "dark"
        : "light";
  }
  document.documentElement.setAttribute("data-resolved-theme", resolved);
}

if (window.matchMedia) {
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    const current = document.documentElement.getAttribute("data-theme") || "system";
    if (current === "system") applyThemePreference("system");
  });
}

document.addEventListener("DOMContentLoaded", () => {
  initSettingsPage();
});

function initSettingsPage() {
  const page = document.querySelector("[data-settings-page]");
  if (!page) return;

  const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";
  const apiCall = async (url, method, body) => {
    const res = await fetch(url, {
      method,
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken,
      },
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || "Request failed.");
    return data;
  };

  // Theme picker
  page.querySelectorAll("[data-theme-choice]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const theme = btn.getAttribute("data-theme-choice");
      page.querySelectorAll("[data-theme-choice]").forEach((b) => b.classList.remove("is-selected"));
      btn.classList.add("is-selected");
      applyThemePreference(theme);
      try {
        await apiCall("/api/settings", "PATCH", { theme });
        if (typeof showToast === "function") showToast(`Theme set to ${theme}.`);
      } catch (err) {
        if (typeof showToast === "function") showToast(err.message, "error");
      }
    });
  });

  // Profile form
  const profileForm = document.getElementById("settings-profile-form");
  if (profileForm) {
    profileForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(profileForm);
      try {
        const res = await apiCall("/api/profile", "PATCH", {
          full_name: fd.get("full_name"),
          email: fd.get("email"),
          avatar_url: fd.get("avatar_url"),
        });
        if (typeof showToast === "function") showToast(res.message || "Profile updated.");
      } catch (err) {
        if (typeof showToast === "function") showToast(err.message, "error");
      }
    });
  }

  // Notifications form
  const notifForm = document.getElementById("settings-notifications-form");
  if (notifForm) {
    notifForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const payload = {};
      notifForm.querySelectorAll('input[type="checkbox"]').forEach((cb) => {
        payload[cb.name] = cb.checked;
      });
      try {
        const res = await apiCall("/api/settings", "PATCH", payload);
        if (typeof showToast === "function") showToast(res.message || "Notification settings saved.");
      } catch (err) {
        if (typeof showToast === "function") showToast(err.message, "error");
      }
    });
  }

  // Productivity preferences form
  const prodForm = document.getElementById("settings-productivity-form");
  if (prodForm) {
    prodForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(prodForm);
      const payload = Object.fromEntries(fd.entries());
      try {
        const res = await apiCall("/api/settings", "PATCH", payload);
        if (typeof showToast === "function") showToast(res.message || "Preferences saved.");
      } catch (err) {
        if (typeof showToast === "function") showToast(err.message, "error");
      }
    });
  }

  // Password form
  const pwForm = document.getElementById("settings-password-form");
  if (pwForm) {
    pwForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(pwForm);
      try {
        const res = await apiCall("/api/account/password", "POST", {
          current_password: fd.get("current_password"),
          new_password: fd.get("new_password"),
          confirm_password: fd.get("confirm_password"),
        });
        pwForm.reset();
        if (typeof showToast === "function") showToast(res.message || "Password updated.");
      } catch (err) {
        if (typeof showToast === "function") showToast(err.message, "error");
      }
    });
  }
}


document.addEventListener("DOMContentLoaded", () => {
  initProfilePhotoWidget();
  initDeleteAccount();
});

function initProfilePhotoWidget() {
  const widget = document.querySelector("[data-photo-widget]");
  if (!widget) return;

  const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";
  const fileInput = document.getElementById("profile-photo-input");
  const chooseBtn = document.getElementById("btn-choose-photo");
  const chooseLabel = document.getElementById("btn-choose-photo-label");
  const removeBtn = document.getElementById("btn-remove-photo");
  const defaultActions = document.getElementById("photo-default-actions");
  const previewActions = document.getElementById("photo-preview-actions");
  const saveBtn = document.getElementById("btn-save-photo");
  const cancelBtn = document.getElementById("btn-cancel-photo");
  const previewBox = document.getElementById("profile-avatar-preview");

  let pendingFile = null;
  let originalHtml = previewBox ? previewBox.innerHTML : "";

  if (chooseBtn && fileInput) {
    chooseBtn.addEventListener("click", () => fileInput.click());
  }

  if (fileInput) {
    fileInput.addEventListener("change", () => {
      const file = fileInput.files && fileInput.files[0];
      if (!file) return;
      pendingFile = file;
      const reader = new FileReader();
      reader.onload = (e) => {
        if (previewBox) {
          previewBox.innerHTML = `<img src="${e.target.result}" alt="Preview" />`;
        }
        if (defaultActions) defaultActions.hidden = true;
        if (previewActions) previewActions.hidden = false;
      };
      reader.readAsDataURL(file);
    });
  }

  if (cancelBtn) {
    cancelBtn.addEventListener("click", () => {
      pendingFile = null;
      if (fileInput) fileInput.value = "";
      if (previewBox) previewBox.innerHTML = originalHtml;
      if (defaultActions) defaultActions.hidden = false;
      if (previewActions) previewActions.hidden = true;
    });
  }

  if (saveBtn) {
    saveBtn.addEventListener("click", async () => {
      if (!pendingFile) return;
      const formData = new FormData();
      formData.append("photo", pendingFile);
      saveBtn.disabled = true;
      try {
        const res = await fetch("/api/profile/photo", {
          method: "POST",
          headers: { "X-CSRFToken": csrfToken },
          body: formData,
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.error || "Upload failed.");
        const cacheBusted = `/api/profile/photo?t=${Date.now()}`;
        if (previewBox) {
          previewBox.innerHTML = `<img src="${cacheBusted}" alt="Profile photo" />`;
          originalHtml = previewBox.innerHTML;
        }
        document.querySelectorAll(".user-avatar").forEach((el) => {
          el.innerHTML = `<img src="${cacheBusted}" alt="Profile photo" />`;
        });
        if (chooseLabel) chooseLabel.textContent = "Change Photo";
        if (removeBtn) removeBtn.hidden = false;
        if (defaultActions) defaultActions.hidden = false;
        if (previewActions) previewActions.hidden = true;
        pendingFile = null;
        if (fileInput) fileInput.value = "";
        if (typeof showToast === "function") showToast("Profile photo updated.");
      } catch (err) {
        if (typeof showToast === "function") showToast(err.message, "error");
      } finally {
        saveBtn.disabled = false;
      }
    });
  }

  if (removeBtn) {
    removeBtn.addEventListener("click", async () => {
      if (!window.confirm("Remove your profile photo and restore the default avatar?")) return;
      try {
        const res = await fetch("/api/profile/photo", {
          method: "DELETE",
          headers: { "X-CSRFToken": csrfToken },
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.error || "Could not remove photo.");
        const nameInput = document.getElementById("settings-full-name");
        const initial = (nameInput?.value || "U").trim().charAt(0).toUpperCase() || "U";
        if (previewBox) {
          previewBox.innerHTML = `<span>${initial}</span>`;
          originalHtml = previewBox.innerHTML;
        }
        document.querySelectorAll(".user-avatar").forEach((el) => {
          el.textContent = initial;
        });
        if (chooseLabel) chooseLabel.textContent = "Add Photo";
        removeBtn.hidden = true;
        if (typeof showToast === "function") showToast("Profile photo removed.");
      } catch (err) {
        if (typeof showToast === "function") showToast(err.message, "error");
      }
    });
  }
}

function initDeleteAccount() {
  const btn = document.getElementById("btn-delete-account");
  if (!btn) return;
  const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";
  btn.addEventListener("click", async () => {
    const password = window.prompt("To permanently delete your account and all tasks, enter your password:");
    if (!password) return;
    try {
      const res = await fetch("/api/account", {
        method: "DELETE",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify({ password }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || "Could not delete account.");
      window.location.href = "/login";
    } catch (err) {
      if (typeof showToast === "function") showToast(err.message, "error");
    }
  });
}

document.addEventListener("DOMContentLoaded", () => {
  initAssistantPage();
});

function initAssistantPage() {
  const page = document.querySelector("[data-assistant-page]");
  if (!page) return;

  const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";
  const form = document.getElementById("ai-chat-form");
  const input = document.getElementById("ai-chat-input");
  const messages = document.getElementById("ai-messages");
  const sendBtn = document.getElementById("ai-send-btn");

  const appendMsg = (text, who) => {
    const div = document.createElement("div");
    div.className = `ai-msg ${who === "user" ? "ai-msg-user" : "ai-msg-bot"}`;
    const p = document.createElement("p");
    p.textContent = text;
    div.appendChild(p);
    messages.appendChild(div);
    messages.scrollTop = messages.scrollHeight;
  };

  let isSending = false;
  const sendPrompt = async (text) => {
    if (!text || isSending) return;
    isSending = true;
    appendMsg(text, "user");
    if (sendBtn) sendBtn.disabled = true;

    const typingDiv = document.createElement("div");
    typingDiv.className = "ai-msg ai-msg-bot";
    typingDiv.innerHTML = `<div class="ai-typing-row"><span>TASKORA AI is thinking...</span><span class="ai-typing-dots"><span></span><span></span><span></span></span></div>`;
    messages.appendChild(typingDiv);
    messages.scrollTop = messages.scrollHeight;

    try {
      const res = await fetch("/api/ai/assistant", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify({ message: text }),
      });
      const data = await res.json().catch(() => ({}));
      typingDiv.remove();
      if (!res.ok) throw new Error(data.error || "Assistant request failed.");
      appendMsg(data.reply || "No response.", "bot");
    } catch (err) {
      typingDiv.remove();
      appendMsg(err.message, "bot");
    } finally {
      isSending = false;
      if (sendBtn) sendBtn.disabled = false;
    }
  };

  if (form) {
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const text = (input?.value || "").trim();
      if (!text) return;
      input.value = "";
      sendPrompt(text);
    });
  }

  page.querySelectorAll("[data-ai-prompt]").forEach((btn) => {
    btn.addEventListener("click", () => {
      sendPrompt(btn.getAttribute("data-ai-prompt"));
    });
  });
}

document.addEventListener("DOMContentLoaded", () => {
  const typeSelect = document.getElementById("task-type-input");
  const examGroup = document.getElementById("exam-fields-group");
  const studyGroup = document.getElementById("study-fields-group");

  const syncTypeFields = () => {
    if (!typeSelect) return;
    const val = typeSelect.value;
    if (examGroup) examGroup.hidden = val !== "exam";
    if (studyGroup) studyGroup.hidden = val !== "study";
  };

  if (typeSelect) {
    typeSelect.addEventListener("change", syncTypeFields);
    syncTypeFields();
  }

  document.querySelectorAll("[data-open-task-modal][data-default-type]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const defType = btn.getAttribute("data-default-type");
      if (typeSelect && defType) {
        typeSelect.value = defType;
        syncTypeFields();
      }
    });
  });
});

document.addEventListener("DOMContentLoaded", () => {
  const subForm = document.getElementById("subject-create-form");
  if (!subForm) return;
  const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";
  subForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const input = document.getElementById("new-subject-name");
    const name = (input?.value || "").trim();
    if (!name) return;
    const res = await fetch("/api/categories", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
      body: JSON.stringify({ name, color: "#7667E8" }),
    });
    if (res.ok) location.reload();
  });
});

document.addEventListener("DOMContentLoaded", () => {
  const page = document.querySelector("[data-assistant-page]");
  if (!page) return;
  const messages = document.getElementById("ai-messages");
  const newChatBtn = document.getElementById("ai-new-chat-btn");
  const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";

  const loadHistory = async () => {
    try {
      const res = await fetch("/api/ai/conversations");
      if (!res.ok) return;
      const data = await res.json();
      const active = data.active_conversation;
      if (active && Array.isArray(active.messages) && active.messages.length > 0) {
        messages.innerHTML = "";
        active.messages.forEach((m) => {
          const div = document.createElement("div");
          div.className = `ai-msg ${m.role === "user" ? "ai-msg-user" : "ai-msg-bot"}`;
          const p = document.createElement("p");
          p.textContent = m.content;
          div.appendChild(p);
          messages.appendChild(div);
        });
        messages.scrollTop = messages.scrollHeight;
      }
    } catch {}
  };

  if (newChatBtn) {
    newChatBtn.addEventListener("click", async () => {
      const res = await fetch("/api/ai/conversations", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
      });
      if (res.ok) {
        messages.innerHTML = '<div class="ai-msg ai-msg-bot"><p>Started a new chat. How can I help you today?</p></div>';
      }
    });
  }

  loadHistory();
});
