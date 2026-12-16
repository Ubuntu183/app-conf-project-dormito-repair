const element = (id) => document.getElementById(id);
const authForm = element("auth-form");
const newTicketForm = element("new-ticket-form");
const editForm = element("edit-form");
const dialog = element("ticket-dialog");
const authError = element("auth-error");
const listError = element("ticket-list-error");
const ticketError = element("ticket-error");
const lockedControls = document.querySelectorAll("[data-lock]");

const statusNames = {
  open: "Открыта",
  in_progress: "В работе",
  closed: "Закрыта",
};
const fieldNames = {
  email: "Электронная почта",
  password: "Пароль",
  location: "Место поломки",
  description: "Описание поломки",
};

class DisplayError extends Error {}

// После перезагрузки страницы для работы с заявками нужно войти заново.
let accessToken = "";
let registering = false;
let busy = false;
let page = 1;
let currentTicket = null;

function showError(target, error) {
  target.textContent = error instanceof DisplayError
    ? error.message
    : "Не удалось выполнить действие. Попробуйте ещё раз.";
}

async function run(target, action) {
  if (busy) return;
  busy = true;
  target.textContent = "";
  // Пока идёт запрос, нельзя отправить его повторно или сменить сеанс.
  lockedControls.forEach((control) => { control.disabled = true; });
  try {
    await action();
  } catch (error) {
    showError(target, error);
  } finally {
    lockedControls.forEach((control) => { control.disabled = false; });
    busy = false;
  }
}

async function request(path, { method = "GET", body } = {}) {
  const headers = { Accept: "application/json" };
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  if (body) headers["Content-Type"] = "application/json";

  let response;
  try {
    response = await fetch(`../${path}`, {
      method,
      headers,
      body: body ? JSON.stringify(body) : undefined,
      cache: "no-store",
    });
  } catch {
    throw new DisplayError("Не удалось связаться с сервером. Проверьте соединение и повторите попытку.");
  }

  if (response.status === 401 && accessToken) {
    endSession("Сеанс истёк. Войдите снова.");
    // Сообщение уже показано на экране входа.
    throw new DisplayError("");
  }
  if (response.status >= 500) {
    throw new DisplayError("Сервис временно недоступен. Попробуйте позже.");
  }
  if (response.status === 204) return;
  const result = await response.json().catch(() => null);
  if (!response.ok) {
    const details = result?.errors?.map(({ field, message }) => {
      const label = fieldNames[field.split(".").at(-1)];
      return label ? `${label} — ${message}` : message;
    });
    throw new DisplayError(details?.join(". ") || result?.detail || "Запрос не выполнен. Попробуйте ещё раз.");
  }
  if (result === null) throw new DisplayError("Сервер вернул неожиданный ответ. Попробуйте ещё раз.");
  return result;
}

function setAuthMode(showRegistration) {
  registering = showRegistration;
  element("auth-title").textContent = registering ? "Регистрация жильца" : "Вход";
  element("auth-submit").textContent = registering ? "Зарегистрироваться" : "Войти";
  element("auth-switch").textContent = registering ? "Вернуться ко входу" : "Зарегистрироваться как жилец";
  element("password-hint").hidden = !registering;
  element("password").autocomplete = registering ? "new-password" : "current-password";
  element("password").value = "";
  element("auth-notice").textContent = "";
  authError.textContent = "";
}

function endSession(message) {
  accessToken = "";
  page = 1;
  currentTicket = null;
  dialog.close();
  element("workspace").hidden = true;
  element("logout").hidden = true;
  element("ticket-list").replaceChildren();
  element("ticket-list-empty").hidden = true;
  element("pagination").hidden = true;
  element("ticket-list-notice").textContent = "";
  listError.textContent = "";
  element("new-ticket-error").textContent = "";
  newTicketForm.reset();
  editForm.reset();
  authForm.reset();
  setAuthMode(false);
  element("auth-panel").hidden = false;
  element("auth-notice").textContent = message;
  element("auth-title").focus();
}

function getCredentials() {
  const email = element("email").value.trim();
  const password = element("password").value;
  if (!email || element("email").validity.typeMismatch) {
    throw new DisplayError("Укажите корректную электронную почту.");
  }
  if (password.length < 12 || password.length > 128) {
    throw new DisplayError("Введите пароль длиной от 12 до 128 символов.");
  }
  return { email, password };
}

function showStatus(target, status) {
  target.dataset.status = status;
  target.textContent = statusNames[status] ?? "Статус неизвестен";
}

function ticketRow(ticket) {
  const row = element("ticket-row").content.firstElementChild.cloneNode(true);
  row.querySelector(".ticket-number").textContent = `Заявка №${ticket.id}`;
  row.querySelector(".ticket-location").textContent = ticket.location ?? "Место не указано";
  // Описание может содержать разметку. Показываем её как обычный текст.
  row.querySelector(".ticket-preview").textContent = ticket.description;
  showStatus(row.querySelector(".status"), ticket.status);
  row.querySelector("button").addEventListener("click", () => run(listError, async () => {
    renderTicket(await request(`tickets/${ticket.id}`));
    dialog.showModal();
    element("ticket-title").focus();
  }));
  return row;
}

async function refreshTickets(requestedPage = page) {
  listError.textContent = "";
  element("ticket-list").setAttribute("aria-busy", "true");
  try {
    let result = await request(`tickets?page=${requestedPage}`);
    const lastPage = Math.max(1, Math.ceil(result.total / result.page_size));
    // После удаления единственной заявки на последней странице возвращаемся назад.
    if (requestedPage > lastPage) result = await request(`tickets?page=${lastPage}`);
    page = result.page;
    element("ticket-list").replaceChildren(...result.items.map(ticketRow));
    const empty = element("ticket-list-empty");
    empty.textContent = "У вас пока нет заявок.";
    empty.hidden = result.items.length > 0;
    const pageCount = Math.max(1, Math.ceil(result.total / result.page_size));
    element("pagination").hidden = pageCount === 1;
    element("previous-page").disabled = page <= 1;
    element("next-page").disabled = page >= pageCount;
    element("page-number").textContent = `Страница ${page} из ${pageCount}`;
  } catch (error) {
    showError(listError, error);
  } finally {
    element("ticket-list").setAttribute("aria-busy", "false");
  }
}

function renderTicket(ticket) {
  currentTicket = ticket;
  element("ticket-title").textContent = `Заявка №${ticket.id}`;
  showStatus(element("ticket-status"), ticket.status);
  element("ticket-location").textContent = ticket.location ?? "Место не указано";
  element("ticket-description").textContent = ticket.description;
  element("ticket-details").hidden = false;
  element("resident-actions").hidden = ticket.status !== "open";
  element("delete-confirmation").hidden = true;
  editForm.hidden = true;
  ticketError.textContent = "";
}

function getTicketDetails(form) {
  const location = form.elements.namedItem("location").value.trim();
  const description = form.elements.namedItem("description").value.trim();
  if (!location) throw new DisplayError("Укажите место поломки.");
  if (!description) throw new DisplayError("Опишите поломку.");
  return { location, description };
}

element("auth-switch").addEventListener("click", () => {
  setAuthMode(!registering);
  element("auth-title").focus();
});
authForm.addEventListener("submit", (event) => {
  event.preventDefault();
  run(authError, async () => {
    const body = getCredentials();
    element("auth-notice").textContent = "";
    if (registering) {
      await request("auth/register", { method: "POST", body });
      setAuthMode(false);
      element("auth-notice").textContent = "Регистрация завершена. Войдите с указанным паролем.";
      element("auth-title").focus();
      return;
    }

    const { access_token: token } = await request("auth/login", { method: "POST", body });
    accessToken = token;
    try {
      const account = await request("auth/me");
      if (account.role !== "resident") throw new DisplayError("Для этой учётной записи кабинет недоступен.");
    } catch (error) {
      accessToken = "";
      throw error;
    }
    authForm.reset();
    element("auth-panel").hidden = true;
    element("workspace").hidden = false;
    element("logout").hidden = false;
    element("workspace-title").focus();
    await refreshTickets(1);
  });
});

element("logout").addEventListener("click", () => run(listError, async () => {
  await request("auth/logout", { method: "POST" });
  endSession("Вы вышли из аккаунта.");
}));
element("refresh").addEventListener("click", () => run(listError, () => refreshTickets()));
element("previous-page").addEventListener("click", () => run(listError, () => refreshTickets(page - 1)));
element("next-page").addEventListener("click", () => run(listError, () => refreshTickets(page + 1)));

newTicketForm.addEventListener("submit", (event) => {
  event.preventDefault();
  run(element("new-ticket-error"), async () => {
    const ticket = await request("tickets", { method: "POST", body: getTicketDetails(newTicketForm) });
    newTicketForm.reset();
    element("ticket-list-notice").textContent = `Заявка №${ticket.id} создана.`;
    await refreshTickets();
  });
});

element("close-ticket").addEventListener("click", () => dialog.close());
dialog.addEventListener("cancel", (event) => {
  if (busy) event.preventDefault();
});
element("start-edit").addEventListener("click", () => {
  ticketError.textContent = "";
  element("ticket-details").hidden = true;
  element("edit-location").value = currentTicket.location ?? "";
  element("edit-description").value = currentTicket.description;
  editForm.hidden = false;
  element("edit-location").focus();
});
element("cancel-edit").addEventListener("click", () => {
  renderTicket(currentTicket);
  element("start-edit").focus();
});
editForm.addEventListener("submit", (event) => {
  event.preventDefault();
  run(ticketError, async () => {
    const ticket = await request(`tickets/${currentTicket.id}`, {
      method: "PUT",
      body: getTicketDetails(editForm),
    });
    renderTicket(ticket);
    element("ticket-title").focus();
    element("ticket-list-notice").textContent = `Изменения в заявке №${ticket.id} сохранены.`;
    await refreshTickets();
  });
});

element("start-delete").addEventListener("click", () => {
  ticketError.textContent = "";
  element("resident-actions").hidden = true;
  element("delete-confirmation").hidden = false;
  element("cancel-delete").focus();
});
element("cancel-delete").addEventListener("click", () => {
  renderTicket(currentTicket);
  element("start-delete").focus();
});
element("confirm-delete").addEventListener("click", () => run(ticketError, async () => {
  const { id } = currentTicket;
  await request(`tickets/${id}`, { method: "DELETE" });
  dialog.close();
  element("ticket-list-notice").textContent = `Заявка №${id} удалена.`;
  await refreshTickets();
}));
