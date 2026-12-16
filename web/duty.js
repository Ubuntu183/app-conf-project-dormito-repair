const transitions = {
  open: { status: "in_progress", label: "Взять в работу" },
  in_progress: { status: "closed", label: "Закрыть заявку" },
};

export function nextDutyTransition(status) {
  // Карточка предлагает ближайший переход. Сервер проверяет роль и актуальный статус.
  return transitions[status];
}

export function ticketPagePath(page, status = "") {
  const query = new URLSearchParams({ page });
  if (status) query.set("status", status);
  return `tickets?${query}`;
}
